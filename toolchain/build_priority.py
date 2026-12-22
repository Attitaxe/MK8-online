"""Size and prioritize the shader/pipeline build workers for the cores the game can use (runtime only).

The build pool (nvn/vulkan/exec.c queues_make) had SDL_GetNumLogicalCPUCores() - 4 workers, at least 4, at normal
priority. On a CPU with 4 logical cores those 4 workers compete with the game's emulated cores, the translation
thread and the frame thread; a process limited to 4 cores of a larger CPU even got 16 workers. Pinned to 4 logical
CPUs with a cold cache, a one-course Grand Prix had 49 frames over 33 ms and a 41 FPS 1% low (24 and 54 with all 20).

The count now comes from the cores the process may run on (its affinity), and with 8 or fewer the pool has half of
them (at least 2) and its threads run below normal priority, so the game's threads come first. A draw that needs a
build still queued runs it itself (buildsync.h), so a lower priority never leaves a pipeline unbuilt.
MK8_BUILD_PRIORITY=0 restores the previous pool size and priority (A/B, diagnosis).
"""

CORES = '''// MK8 (toolchain/build_priority.py): the logical cores this process may run on (its affinity)
#ifdef _WIN32
__declspec(dllimport) void *__stdcall GetCurrentProcess(void);
__declspec(dllimport) void *__stdcall GetCurrentThread(void);
__declspec(dllimport) int __stdcall GetProcessAffinityMask(void *process, unsigned long long *mask, unsigned long long *system);
__declspec(dllimport) int __stdcall SetThreadPriority(void *thread, int priority);
#else
#include <unistd.h>
#endif
// These startup queries can run concurrently on newly created workers.
int mk8_usable_cores(void) {
    int n = 0;
#ifdef _WIN32
    unsigned long long mask = 0, system = 0;
    if (GetProcessAffinityMask(GetCurrentProcess(), &mask, &system)) n = __builtin_popcountll(mask);
#else
    n = (int)sysconf(_SC_NPROCESSORS_ONLN);
#endif
    return n > 0 ? n : 1;
}
bool mk8_build_priority_on(void) {  // MK8_BUILD_PRIORITY=0: the previous pool size and priority
    const char *e = getenv("MK8_BUILD_PRIORITY");
    return !e || e[0] != '0';
}
static void mk8_build_thread_priority(void) {  // with few cores, the game's threads come first
    if (!mk8_build_priority_on() || mk8_usable_cores() > 8) return;
#ifdef _WIN32
    SetThreadPriority(GetCurrentThread(), -1);  // THREAD_PRIORITY_BELOW_NORMAL
#else
    if (nice(5) == -1) { /* (unchanged priority) */ }
#endif
}
'''
INCLUDE = '#include "buildsync.h"\n'
WORKER = 'static void *worker(void *a) {\n    JobQueue *q = a;\n'
WORKER_NEW = WORKER + '    mk8_build_thread_priority();  // MK8 (toolchain/build_priority.py)\n'
POOL = '    int n = SDL_GetNumLogicalCPUCores() - 4;\n    if (n < 4) n = 4;\n'
POOL_NEW = '''    // MK8 (toolchain/build_priority.py): the cores the process may use; with 8 or fewer, half of them (at least 2)
    extern int mk8_usable_cores(void);
    extern bool mk8_build_priority_on(void);
    int cores = mk8_build_priority_on() ? mk8_usable_cores() : SDL_GetNumLogicalCPUCores();
    int n = cores - 4;
    if (n < 4) n = cores <= 8 && mk8_build_priority_on() ? (cores / 2 > 2 ? cores / 2 : 2) : 4;
'''


def replace(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f'Build priority boundary changed: {old[:80]}')
    return text.replace(old, new)


def prepare(runtime):
    buildsync = runtime/'nvn/buildsync.c'
    text = buildsync.read_text(encoding='utf-8')
    text = replace(text, INCLUDE, INCLUDE + CORES)
    buildsync.write_text(replace(text, WORKER, WORKER_NEW), encoding='utf-8')
    execute = runtime/'nvn/vulkan/exec.c'
    execute.write_text(replace(execute.read_text(encoding='utf-8'), POOL, POOL_NEW), encoding='utf-8')
