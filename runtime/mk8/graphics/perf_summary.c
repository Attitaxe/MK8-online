// Frame time summary in game.log, so a performance report carries numbers without any debug variable
// (toolchain/perf_summary.py). One line per course when the next one starts (so it survives a later crash) and one
// for the session at exit: average FPS, 1% and 0.1% lows, frames over 33/50/100 ms with the share that had a
// shader compile or fell in the first seconds of a course, the worst frame, and the pauses left out of the stats.
#include <stdatomic.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "rt.h"

_Atomic uint64_t mk8_perf_compiles;  // pipelines and programs compiled (exec.c), never reset

// The course being played, from the RomFS reads (the upstream hooks are weak and MK8 had none): the folder of the
// last Course/<folder>/ file read. The service thread writes it, so it alternates two buffers behind an atomic
// pointer. It also names the course in the periodic "[vk] t=... level" line.
static char course_names[2][48];
static _Atomic(const char *) current_course = "";

void romfs_file_read_hook(const char *path) {
    const char *c = path ? strstr(path, "Course/") : NULL;
    if (!c) return;
    c += 7;
    size_t n = strcspn(c, "/");
    if (!n || n >= sizeof course_names[0] || c[n] != '/' || (n == 6 && !strncmp(c, "Common", 6))) return;
    const char *now = atomic_load_explicit(&current_course, memory_order_acquire);
    if (!strncmp(now, c, n) && !now[n]) return;
    static int which;
    char *next = course_names[which ^= 1];
    memcpy(next, c, n);
    next[n] = 0;
    atomic_store_explicit(&current_course, next, memory_order_release);
}

const char *game_level_name(void) { return atomic_load_explicit(&current_course, memory_order_acquire); }

enum { MK8_PERF_BUCKETS = 250 };      // 1 ms each; the last one holds every longer frame
#define MK8_PERF_PAUSE_MS 2000.0      // minimized window, a long load: counted apart, outside the stats
#define MK8_PERF_ENTRY_S 5.0          // a course's first seconds: its own count of long frames

typedef struct {
    uint64_t frames, over33, over50, over100, compiled, entry, pauses;
    double total_ms, worst_ms;
    uint32_t hist[MK8_PERF_BUCKETS];
    char level[48];
} Mk8PerfSpan;

static Mk8PerfSpan session, course;
static uint64_t seen_compiles;
static double elapsed_s, entry_until_s;
static bool started;

static void add(Mk8PerfSpan *s, double ms, bool compiled, bool entry) {
    if (ms >= MK8_PERF_PAUSE_MS) { s->pauses++; return; }
    s->frames++;
    s->total_ms += ms;
    if (ms > s->worst_ms) s->worst_ms = ms;
    unsigned bucket = ms >= MK8_PERF_BUCKETS - 1 ? MK8_PERF_BUCKETS - 1 : (unsigned)ms;
    s->hist[bucket]++;
    if (ms > 33.4) s->over33++;
    if (ms > 50) s->over50++;
    if (ms > 100) {
        s->over100++;
        if (compiled) s->compiled++;
        if (entry) s->entry++;
    }
}

// The FPS of the frame time that the slowest `fraction` of frames reach or exceed.
static double low_fps(const Mk8PerfSpan *s, double fraction) {
    uint64_t want = (uint64_t)(s->frames * fraction), seen = 0;
    if (!want) want = 1;
    for (int b = MK8_PERF_BUCKETS - 1; b >= 0; --b) {
        seen += s->hist[b];
        if (seen >= want) return 1000.0 / (b + 0.5);
    }
    return 0;
}

static void report(const char *what, const Mk8PerfSpan *s) {
    if (s->frames < 120) return;  // (a menu glimpse or a course left at once)
    // The present rate estimates simulation speed. It does not read the in-game clock.
    double fps = 1000.0 * s->frames / s->total_ms, speed = fps >= 59.5 ? 100.0 : 100.0 * fps / 60.0;
    LOG("[mk8:perf] %s%s%s: %llu frames, %.1f fps average (estimated game speed %.0f%%), 1%% low %.0f fps, 0.1%% low %.0f fps; "
        "over 33 ms %llu, over 50 ms %llu, over 100 ms %llu (%llu with shader compiles, %llu at course entry); "
        "worst %.0f ms; pauses over 2 s %llu\n",
        what, s->level[0] ? " " : "", s->level, (unsigned long long)s->frames, fps, speed,
        low_fps(s, 0.01), low_fps(s, 0.001), (unsigned long long)s->over33, (unsigned long long)s->over50,
        (unsigned long long)s->over100, (unsigned long long)s->compiled, (unsigned long long)s->entry, s->worst_ms,
        (unsigned long long)s->pauses);
}

// Called once per presented frame with the time since the previous one and the current level name.
void mk8_perf_frame(double gap_s, const char *level) {
    if (!started) {  // (the first present has no previous one)
        started = true;
        return;
    }
    if (gap_s <= 0) return;
    elapsed_s += gap_s;
    if (!level) level = "";
    if (strncmp(level, course.level, sizeof course.level - 1)) {
        report("course", &course);
        memset(&course, 0, sizeof course);
        snprintf(course.level, sizeof course.level, "%s", level);
        entry_until_s = elapsed_s + MK8_PERF_ENTRY_S;
    }
    uint64_t compiles = atomic_load_explicit(&mk8_perf_compiles, memory_order_relaxed);
    bool compiled = compiles != seen_compiles;
    seen_compiles = compiles;
    bool entry = level[0] && elapsed_s < entry_until_s;
    add(&session, gap_s * 1000.0, compiled, entry);
    add(&course, gap_s * 1000.0, compiled, entry);
}

void mk8_perf_report(void) {
    report("course", &course);
    report("session", &session);
}
