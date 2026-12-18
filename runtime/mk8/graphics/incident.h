// Included in device.c. Input only posts a request. The present thread owns the history and files.
#include <stdatomic.h>
#include <stdbool.h>
#include <time.h>

enum { INCIDENT_HISTORY = 4096, INCIDENT_LIMIT = 3 };
typedef struct {
    uint64_t frame, ms, compiles;
    double gap_ms;
    char course[48];
} IncidentFrame;

static IncidentFrame incident_frames[INCIDENT_HISTORY];
static uint64_t incident_count;
typedef struct {
    uint64_t start, flush, written;
    char log[128];
} IncidentTimeline;
static IncidentTimeline manual_timeline, hitch_timeline;
static bool incident_readback;
static unsigned incident_id;
static _Atomic int incident_state; // 0 idle, 1 requested, 2 collecting, 3 full
static const char *incident_dir;

#include "../../net/mk8_social.h"
extern void menu_notice(const char *, double) __attribute__((weak));

bool mk8_incident_request(void) {
    if (!getenv("MK8_INCIDENT_DIR")) return false;
    int idle = 0;
    if (!atomic_compare_exchange_strong(&incident_state, &idle, 1) && idle == 3 && menu_notice)
        menu_notice(mk8_ui_text("Limite de 3 registros", "3 incident limit reached", "Límite de 3 registros"), 2);
    return true;
}

static void incident_path(char *out, size_t size, const char *extension) {
    snprintf(out, size, "%s/incident-%u.%s", incident_dir, incident_id, extension);
}

static void incident_begin(IncidentTimeline *t, uint64_t ms) {
    t->start = ms;
    t->flush = 0;
    t->written = incident_count > INCIDENT_HISTORY ? incident_count - INCIDENT_HISTORY : 0;
    while (t->written < incident_count &&
           incident_frames[t->written % INCIDENT_HISTORY].ms + 30000 < ms)
        ++t->written;
}

// The existing window readback captures only the game. Never replace a scripted capture.
static bool incident_mark(uint64_t frame, bool available, char *path, size_t size, unsigned w, unsigned h) {
    incident_readback = !available;
    if (atomic_load(&incident_state) != 1) return false;
    incident_dir = getenv("MK8_INCIDENT_DIR");
    if (!incident_dir) return false;
    ++incident_id;
    bool photo = available && getenv("MK8_INCIDENT_PNG") && w && h && (uint64_t)w * h <= 3840u * 2160u;
    incident_path(manual_timeline.log, sizeof manual_timeline.log, "log");
    FILE *file = fopen(manual_timeline.log, "wb");
    if (!file) {
        --incident_id;
        atomic_store(&incident_state, 0);
        LOG("[incident] cannot open timeline\n");
        return false;
    }
    incident_begin(&manual_timeline, SDL_GetTicks());
    fprintf(file, "incident=%u unix=%lld frame=%llu ticks_ms=%llu window=%ux%u screenshot_requested=%d\n",
            incident_id, (long long)time(NULL), (unsigned long long)frame,
            (unsigned long long)manual_timeline.start, w, h, photo);
    fprintf(file, "relative_ms frame gap_ms total_compiles course\n");
    fclose(file);
    LOG("[incident] %u frame=%llu ticks_ms=%llu\n", incident_id,
        (unsigned long long)frame, (unsigned long long)manual_timeline.start);
    atomic_store(&incident_state, 2);
    if (photo) incident_path(path, size, "png");
    return photo;
}

static bool incident_append(IncidentTimeline *t, uint64_t ms) {
    bool done = ms >= t->start + 5000;
    if (!done && t->flush && ms < t->flush + 1000) return false;
    // Flush the prehistory immediately so a crash during the following five seconds still leaves evidence.
    FILE *file = fopen(t->log, "ab");
    if (file) {
        if (incident_count - t->written > INCIDENT_HISTORY) t->written = incident_count - INCIDENT_HISTORY;
        while (t->written < incident_count) {
            IncidentFrame *f = &incident_frames[t->written++ % INCIDENT_HISTORY];
            fprintf(file, "%lld %llu %.2f %llu %s\n", (long long)f->ms - (long long)t->start,
                    (unsigned long long)f->frame, f->gap_ms, (unsigned long long)f->compiles, f->course);
        }
        if (done) fprintf(file, "end\n");
        int failed = ferror(file);
        if (fclose(file) || failed) LOG("[incident] timeline write failed\n");
        else if (t == &manual_timeline && !t->flush && menu_notice) {
            // Notify only after readback, so the notice cannot cover the reported problem.
            char notice[96];
            snprintf(notice, sizeof notice, "%s %u/3", mk8_ui_text("Registro", "Incident", "Incidente"), incident_id);
            menu_notice(notice, 2);
        }
    } else LOG("[incident] cannot append timeline\n");
    t->flush = ms;
    return done;
}

static void incident_tick(uint64_t frame, uint64_t ms, double gap_ms, const char *course) {
    static int enabled = -1;
    if (enabled < 0) enabled = getenv("MK8_INCIDENT_DIR") != NULL;
    if (!enabled) return;
    extern _Atomic uint64_t mk8_perf_compiles __attribute__((weak));
    IncidentFrame *row = &incident_frames[incident_count++ % INCIDENT_HISTORY];
    row->frame = frame;
    row->ms = ms;
    row->compiles = &mk8_perf_compiles ? atomic_load_explicit(&mk8_perf_compiles, memory_order_relaxed) : 0;
    if (!course || !*course) course = "-";
    size_t length = strnlen(course, sizeof row->course - 1);
    memcpy(row->course, course, length);
    row->course[length] = 0;
    // Presentation timestamps have millisecond precision. Avoid threshold drift from seconds conversion.
    gap_ms = row->gap_ms = (uint64_t)(gap_ms + 0.5);
    static uint64_t course_since;
    IncidentFrame *prev = &incident_frames[(incident_count - 2) % INCIDENT_HISTORY];
    if (incident_count == 1 || strcmp(prev->course, row->course) || gap_ms >= 2000)
        course_since = ms;

    // Match the performance summary's long-frame, pause and course-entry thresholds.
    // Ignore capture overhead. A manual mark always retains its own slot and follow-up.
    bool manual = atomic_load(&incident_state) == 2;
    if (!hitch_timeline.log[0] && !manual && !incident_readback && ms >= course_since + 5000 &&
        gap_ms > 100 && gap_ms < 2000 && strcmp(course, "-") && strcmp(course, "Gu_Menu")) {
        snprintf(hitch_timeline.log, sizeof hitch_timeline.log, "%s/hitch.log", getenv("MK8_INCIDENT_DIR"));
        FILE *file = fopen(hitch_timeline.log, "wb");
        if (file) {
            incident_begin(&hitch_timeline, ms);
            fprintf(file, "trigger=frame_gap unix=%lld frame=%llu ticks_ms=%llu gap_ms=%.2f compile_delta=%llu\n",
                    (long long)time(NULL), (unsigned long long)frame, (unsigned long long)ms, gap_ms,
                    (unsigned long long)(row->compiles - prev->compiles));
            fprintf(file, "relative_ms frame gap_ms total_compiles course\n");
            fclose(file);
        } else LOG("[incident] cannot open hitch timeline\n");
    }
    incident_readback = false;
    if (hitch_timeline.start && incident_append(&hitch_timeline, ms)) hitch_timeline.start = 0;
    if (manual && incident_append(&manual_timeline, ms))
        atomic_store(&incident_state, incident_id == INCIDENT_LIMIT ? 3 : 0);
}
