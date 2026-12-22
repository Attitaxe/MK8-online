"""Build a course's graphics pipelines while it loads, and hand them to the game (runtime/mk8/graphics/pipeline_warm.c).

Entering a course creates hundreds of pipelines on the draw path: with every cache warm (driver cache, translation
pack, SPIR-V pack) each still costs 0.4-0.7 ms in vkCreateGraphicsPipelines, and draws wait for or skip their pipeline
meanwhile (UHD 620 laptop, Windows 10, 20/12/2026: 294 ms worst frame on entering Mario Kart Stadium, 4,391 draws
skipped in the course's first seconds). The earlier opt-in replay (cache/pipeline_recipes2.bin) only filled the driver
cache at the first frame and destroyed what it built, so the game still paid that creation; it measured no gain.

Now every pipeline the game creates is recorded once per course (game_level_name(), the folder of the last
Course/<name>/ file read) with the SPIR-V pack identity of its stages and its key, in cache/pipeline_recipes3.bin: no
shader text or guest bytes. When a course starts loading, low-priority warm-up threads rebuild that course's recipes
from the SPIR-V pack (no translation, no GLSL compile) and leave the pipelines in a pool; build_pipeline then takes
the one already built for the same stages and key instead of creating it. The pipeline is the one the game would have
created (same SPIR-V, same key, same create info), so rendering is unchanged. The game never waits for the warm-up:
what it has not finished, the game builds as before and the warm-up's copy is destroyed; what no draw took is
destroyed when the next course starts loading.

Opt-in: MK8_PIPELINE_WARM=1 turns on recording, warm-up and pool; without it the game creates every pipeline, as
upstream. On the UHD 620 laptop (i3-10110U, 2 cores / 4 threads, 20/12/2026) three alternated races each way showed no
gain: 482-516 pipelines were taken per race and none was built late, but the course-entry worst frame (278-459 ms
against 337-460 ms) and the skipped draws (980-4,288 against 847-2,286) are set by the game's program builds
(translation, SPIR-V, modules), which the warm-up cannot do without the game's code, and vary widely run to run.
"""
from pathlib import Path

DECLARE = "typedef struct { PipeKey k; uint64_t hash; VkPipeline pipe; _Atomic int state; BuildJob job; bool async; } Pipe;  // state: BUILD_*\n"
DECLARED = (
    DECLARE
    + "static void mk8_pipe_record(const PipeKey *k);  // MK8 (toolchain/pipeline_warm.py)\n"
    + "static bool mk8_pipe_adopt(const PipeKey *k, VkPipeline *pipe);  // MK8 (toolchain/pipeline_warm.py)\n"
)

CREATE = "    VkResult r = vkCreateGraphicsPipelines(g_vk.dev, g_vk.pcache, 1, &pi, NULL, &pp->pipe);\n"
ADOPT = (
    "    // MK8 (toolchain/pipeline_warm.py): the same pipeline, built ahead while the course loaded, when it is ready\n"
    "    VkResult r = mk8_pipe_adopt(k, &pp->pipe) ? VK_SUCCESS\n"
    "                                              : vkCreateGraphicsPipelines(g_vk.dev, g_vk.pcache, 1, &pi, NULL, &pp->pipe);\n"
)
RECORD = "    if (r == VK_SUCCESS) mk8_pipe_record(&pp->k);  // MK8 (toolchain/pipeline_warm.py)\n"

TAIL = """    int v = r == VK_SUCCESS ? BUILD_READY : BUILD_FAILED;
    if (pp->async) build_finish(&pp->state, v);
    else atomic_store(&pp->state, v);
}
"""

WARM = r"""
#ifdef __linux__
#include <unistd.h>
#elif defined(_WIN32)
__declspec(dllimport) void *__stdcall GetCurrentThread(void);
__declspec(dllimport) int __stdcall SetThreadPriority(void *thread, int priority);
#endif
// MK8 (toolchain/pipeline_warm.py): record the pipelines each course creates; while a course loads, build its recorded
// pipelines ahead from the SPIR-V pack and let build_pipeline take them (runtime/mk8/graphics/pipeline_warm.c).
#define PW_RECIPE (48 + sizeof(PipeKey))  // a recipe: the stages' pack identities, then the key (no program pointer)
extern const char *game_level_name(void);
bool mk8pw_on(void);
void mk8pw_open(size_t key_size);
void mk8pw_id(const uint64_t spv[6], const void *key, size_t key_size, uint64_t id[2]);
void mk8pw_record(const char *course, const uint64_t spv[6], const void *key, size_t key_size);
size_t mk8pw_course(const char *course, size_t key_size, uint8_t **out);
bool mk8pw_take(const uint64_t id[2], uint64_t *pipe);
bool mk8pw_begin(const uint64_t id[2]);
bool mk8pw_finish(const uint64_t id[2], uint64_t pipe);
size_t mk8pw_drop(uint64_t **pipes);
void mk8pw_counts(uint64_t *recorded, uint64_t *built, uint64_t *taken, uint64_t *late, uint64_t *dropped);
uint32_t *mk8_spirv_load_checked(uint64_t key, uint64_t check, size_t *nwords);
int mk8_usable_cores(void);

static _Thread_local int pw_warming;  // a warm-up thread: its builds are neither recorded nor taken from the pool

// The pool's view of a key: the program's stage identities and the key without the program pointer.
static bool pw_key(const PipeKey *k, PipeKey *out, const uint64_t **spv) {
    if (pw_warming || !mk8pw_on() || !k || !k->prog) return false;
    const uint64_t *s = &k->prog->mk8_spv[0][0];
    if (!s[0] || !s[2]) return false;  // (no pack identity: the pack is off, or the stages bypassed it)
    memcpy(out, k, sizeof *out);
    out->prog = NULL;
    *spv = s;
    return true;
}

static void mk8_pipe_record(const PipeKey *k) {
    PipeKey key;
    const uint64_t *spv;
    if (pw_key(k, &key, &spv)) mk8pw_record(game_level_name(), spv, &key, sizeof key);
}

static bool mk8_pipe_adopt(const PipeKey *k, VkPipeline *pipe) {
    PipeKey key;
    const uint64_t *spv;
    uint64_t id[2], h = 0;
    if (!pw_key(k, &key, &spv)) return false;
    mk8pw_id(spv, &key, sizeof key, id);
    if (!mk8pw_take(id, &h)) return false;
    *pipe = (VkPipeline)(uintptr_t)h;
    return true;
}

static void pw_program_done(Prog *p, bool failed);

// A private program from the pack alone: the stages' SPIR-V, their bindings and the shared layout the game's own
// program gets (make_layout). Never in the game's program table. NULL when the pack no longer holds a stage.
static Prog *pw_program(const uint64_t spv[6]) {
    if (spv[4] && !g_vk.geometry) return NULL;
    uint32_t *w[3] = {NULL, NULL, NULL};
    size_t n[3] = {0, 0, 0};
    Prog *p = NULL;
    for (int s = 0; s < 3; s++)
        if (spv[2 * s] && !(w[s] = mk8_spirv_load_checked(spv[2 * s], spv[2 * s + 1], &n[s]))) goto out;
    if (!(p = calloc(1, sizeof *p))) goto out;
    for (int s = 0; s < 3; s++)
        if (w[s]) p->nbinds += vk_reflect(w[s], n[s], p->binds + p->nbinds, MAX_BIND - p->nbinds);
    p->vs = vk_module(w[0], n[0]);
    p->fs = vk_module(w[1], n[1]);
    if (w[2]) p->gs = vk_module(w[2], n[2]);
    p->layout = make_layout(p, w[2] ? 3 : 2, VK_SHADER_STAGE_VERTEX_BIT, VK_SHADER_STAGE_FRAGMENT_BIT);
    memcpy(p->mk8_spv, spv, sizeof p->mk8_spv);
    if (!p->vs || !p->fs || (w[2] && !p->gs)) {  // (a module the driver refused: no pipeline from it)
        pw_program_done(p, true);
        p = NULL;
    }
out:
    for (int s = 0; s < 3; s++) free(w[s]);
    return p;
}

// After its pipelines: the modules go (a pipeline keeps what it needs). The layout reference stays, as the game's
// programs keep theirs: a pipeline handed to the game was created with it.
static void pw_program_done(Prog *p, bool failed) {
    if (p->vs) vkDestroyShaderModule(g_vk.dev, p->vs, NULL);
    if (p->fs) vkDestroyShaderModule(g_vk.dev, p->fs, NULL);
    if (p->gs) vkDestroyShaderModule(g_vk.dev, p->gs, NULL);
    if (failed) {  // (nothing was built with it; toolchain/descriptor_cache.py turns these lines into a release)
    if (p->layout) vkDestroyPipelineLayout(g_vk.dev, p->layout, NULL);
    for (int i = 0; i < 3; i++)
        if (p->set_layout[i]) vkDestroyDescriptorSetLayout(g_vk.dev, p->set_layout[i], NULL);
    }
    free(p);
}

typedef struct {
    const char *course;
    uint8_t *recipes;
    size_t n, *groups, ngroups;  // groups: the first recipe of each program, in recorded order
    _Atomic size_t next;
    _Atomic int built, skipped, stopped;
} PwPass;

static bool pw_course_is(const char *course) {
    const char *now = game_level_name();
    return now && !strcmp(now, course);
}

static void *pw_worker(void *arg) {
    PwPass *w = arg;
    pw_warming = 1;
#ifdef __linux__
    if (nice(10) == -1) { /* (unchanged priority) */ }
#elif defined(_WIN32)
    SetThreadPriority(GetCurrentThread(), -2);  // THREAD_PRIORITY_LOWEST: below the game and its build pool
#endif
    for (size_t g; !atomic_load(&w->stopped) && (g = atomic_fetch_add(&w->next, 1)) < w->ngroups;) {
        const uint8_t *first = w->recipes + w->groups[g] * PW_RECIPE;
        Prog *p = NULL;
        bool used = false;
        for (size_t i = w->groups[g]; i < w->n; i++) {
            const uint8_t *r = w->recipes + i * PW_RECIPE;
            if (memcmp(r, first, 48)) continue;
            if (!pw_course_is(w->course)) { atomic_store(&w->stopped, 1); break; }  // (the next course is loading)
            uint64_t spv[6], id[2];
            memcpy(spv, r, 48);
            mk8pw_id(spv, r + 48, sizeof(PipeKey), id);
            if (!mk8pw_begin(id)) continue;  // (the game has it, or it is already built)
            if (!p && !(p = pw_program(spv))) {
                mk8pw_finish(id, 0);
                atomic_fetch_add(&w->skipped, 1);
                break;
            }
            Pipe tmp;
            memset(&tmp, 0, sizeof tmp);
            memcpy(&tmp.k, r + 48, sizeof tmp.k);
            tmp.k.prog = p;
            tmp.async = false;
            build_pipeline(&tmp);
            uint64_t h = atomic_load(&tmp.state) == BUILD_READY ? (uint64_t)(uintptr_t)tmp.pipe : 0;
            if (h) used = true;
            if (!mk8pw_finish(id, h) && h) vkDestroyPipeline(g_vk.dev, tmp.pipe, NULL);  // (the game made its own)
            if (h) atomic_fetch_add(&w->built, 1);
            else atomic_fetch_add(&w->skipped, 1);
        }
        if (p) pw_program_done(p, !used);
    }
    return NULL;
}

// Build a course's recipes ahead, on 1-3 lowest-priority threads by the cores the process may use.
static void pw_warm_course(const char *course) {
    PwPass w;
    memset(&w, 0, sizeof w);
    w.course = course;
    w.n = mk8pw_course(course, sizeof(PipeKey), &w.recipes);
    if (!w.n) return;
    w.groups = malloc(w.n * sizeof *w.groups);
    if (!w.groups) { free(w.recipes); return; }
    for (size_t i = 0; i < w.n; i++) {
        size_t j = 0;
        while (j < w.ngroups && memcmp(w.recipes + w.groups[j] * PW_RECIPE, w.recipes + i * PW_RECIPE, 48)) j++;
        if (j == w.ngroups) w.groups[w.ngroups++] = i;
    }
    int cores = mk8_usable_cores(), nt = cores <= 4 ? 1 : cores <= 8 ? 2 : 3;
    uint64_t t0 = SDL_GetTicksNS();
    pthread_t t[3];
    int started = 0;
    for (int i = 0; i < nt; i++)
        if (pthread_create(&t[started], NULL, pw_worker, &w) == 0) started++;
    for (int i = 0; i < started; i++) pthread_join(t[i], NULL);
    LOG("[mk8:pipelines] %s: %zu recipes of %zu programs, %d built ahead, %d not, %s in %.2f s (%d threads)\n", course,
        w.n, w.ngroups, atomic_load(&w.built), atomic_load(&w.skipped),
        atomic_load(&w.stopped) ? "stopped (course changed)" : "done", (double)(SDL_GetTicksNS() - t0) / 1e9, started);
    free(w.groups);
    free(w.recipes);
}

// The counts so far, when they changed since the last time (force: always).
static void pw_counts_log(bool force) {
    static uint64_t last = ~0ull;
    uint64_t recorded, built, taken, late, dropped;
    mk8pw_counts(&recorded, &built, &taken, &late, &dropped);
    uint64_t now = recorded + built * 3 + taken * 7 + late * 11 + dropped * 13;
    if (!force && now == last) return;
    last = now;
    LOG("[mk8:pipelines] so far: %llu built ahead, %llu taken by draws, %llu unused, %llu late; %llu recorded\n",
        (unsigned long long)built, (unsigned long long)taken, (unsigned long long)dropped, (unsigned long long)late,
        (unsigned long long)recorded);
}

// The pipelines built ahead that no draw took (they were never bound): destroyed when the next course loads.
static void pw_drop(void) {
    uint64_t *pipes = NULL;
    size_t n = mk8pw_drop(&pipes);
    for (size_t i = 0; i < n; i++) vkDestroyPipeline(g_vk.dev, (VkPipeline)(uintptr_t)pipes[i], NULL);
    free(pipes);
    pw_counts_log(true);
}

static void *pw_thread(void *arg) {
    (void)arg;
    pw_warming = 1;
#ifdef __linux__
    if (nice(10) == -1) { /* (unchanged priority) */ }
#elif defined(_WIN32)
    SetThreadPriority(GetCurrentThread(), -2);
#endif
    mk8pw_open(sizeof(PipeKey));
    char course[48] = "";
    for (unsigned tick = 1;; tick++) {
        SDL_Delay(50);
        if (tick % 600 == 0) pw_counts_log(false);  // (every 30 s, when something changed)
        const char *now = game_level_name();
        if (!now || !strcmp(now, course)) continue;
        bool had = course[0] != 0;
        snprintf(course, sizeof course, "%s", now);
        if (had) pw_drop();
        if (course[0]) pw_warm_course(course);
    }
    return NULL;
}

// At the first presented frame: the thread that follows the course being loaded.
void mk8_pipeline_warm_start(void) {
    static atomic_flag started = ATOMIC_FLAG_INIT;
    if (atomic_flag_test_and_set(&started) || !mk8pw_on()) return;
    pthread_t t;
    if (pthread_create(&t, NULL, pw_thread, NULL) == 0) pthread_detach(t);
}
"""

FRAME_END = "void vk_frame_end(const char *shot_path) { frame_end(shot_path, 0); }\n"
FRAME_END_AT = "void vk_frame_end_at(const char *shot_path, uint64_t present_at_ns) { frame_end(shot_path, present_at_ns ? present_at_ns : 1); }\n"
WARM_DECL = (
    "extern void mk8_pipeline_warm_start(void);  // MK8 (toolchain/pipeline_warm.py)\n"
)
FRAME_END_WARM = (
    WARM_DECL
    + "void vk_frame_end(const char *shot_path) { mk8_pipeline_warm_start(); frame_end(shot_path, 0); }\n"
)
FRAME_END_AT_WARM = (
    WARM_DECL
    + "void vk_frame_end_at(const char *shot_path, uint64_t present_at_ns) { mk8_pipeline_warm_start(); "
    "frame_end(shot_path, present_at_ns ? present_at_ns : 1); }\n"
)


def prepare(runtime: Path):
    exec_c = runtime / "nvn/vulkan/exec.c"
    text = exec_c.read_text(encoding="utf-8")
    if "mk8_pipe_record" not in text:
        if "mk8_spv[3][2]" not in text:
            raise ValueError("Pipeline warm-up needs the stage identities of toolchain/stage_compile.py")
        for old, what in ((DECLARE, "Pipe type"), (CREATE, "pipeline creation"), (TAIL, "pipeline build tail")):
            if text.count(old) != 1:
                raise ValueError(f"Pipeline warm-up boundary changed upstream: {what}")
        text = (
            text.replace(DECLARE, DECLARED, 1)
            .replace(CREATE, ADOPT, 1)
            .replace(TAIL, RECORD + TAIL + WARM, 1)
        )
        exec_c.write_text(text, encoding="utf-8")
    device_c = runtime / "nvn/vulkan/device.c"
    text = device_c.read_text(encoding="utf-8")
    if "mk8_pipeline_warm_start" in text:
        return
    if text.count(FRAME_END) != 1 or text.count(FRAME_END_AT) != 1:
        raise ValueError("Present boundary changed upstream")
    text = text.replace(FRAME_END, FRAME_END_WARM, 1).replace(
        FRAME_END_AT, FRAME_END_AT_WARM, 1
    )
    device_c.write_text(text, encoding="utf-8")
