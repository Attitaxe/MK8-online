// Included in device.c. Input only posts a request. The present thread owns the history and files.
#include <stdatomic.h>
#include <time.h>

enum { INCIDENT_HISTORY = 4096, INCIDENT_LIMIT = 3 };
typedef struct {
    uint64_t frame, ms, compiles;
    double gap_ms;
    char course[48];
} IncidentFrame;

static IncidentFrame incident_frames[INCIDENT_HISTORY];
static uint64_t incident_count, incident_start, incident_flush, incident_written;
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

// The existing window readback captures only the game. Never replace a scripted capture.
static bool incident_mark(uint64_t frame, bool available, char *path, size_t size, unsigned w, unsigned h) {
    if (atomic_load(&incident_state) != 1) return false;
    incident_dir = getenv("MK8_INCIDENT_DIR");
    if (!incident_dir) return false;
    ++incident_id;
    incident_start = SDL_GetTicks();
    incident_flush = 0;
    incident_written = incident_count > INCIDENT_HISTORY ? incident_count - INCIDENT_HISTORY : 0;
    while (incident_written < incident_count &&
           incident_frames[incident_written % INCIDENT_HISTORY].ms + 30000 < incident_start)
        ++incident_written;
    bool photo = available && getenv("MK8_INCIDENT_PNG") && w && h && (uint64_t)w * h <= 3840u * 2160u;
    char log[128];
    incident_path(log, sizeof log, "log");
    FILE *file = fopen(log, "wb");
    if (!file) {
        --incident_id;
        atomic_store(&incident_state, 0);
        LOG("[incident] cannot open timeline\n");
        return false;
    }
    fprintf(file, "incident=%u unix=%lld frame=%llu ticks_ms=%llu window=%ux%u screenshot_requested=%d\n",
            incident_id, (long long)time(NULL), (unsigned long long)frame,
            (unsigned long long)incident_start, w, h, photo);
    fprintf(file, "relative_ms frame gap_ms total_compiles course\n");
    fclose(file);
    LOG("[incident] %u frame=%llu ticks_ms=%llu\n", incident_id,
        (unsigned long long)frame, (unsigned long long)incident_start);
    atomic_store(&incident_state, 2);
    if (photo) incident_path(path, size, "png");
    return photo;
}

static void incident_tick(uint64_t frame, uint64_t ms, double gap_ms, const char *course) {
    static int enabled = -1;
    if (enabled < 0) enabled = getenv("MK8_INCIDENT_DIR") != NULL;
    if (!enabled) return;
    extern _Atomic uint64_t mk8_perf_compiles __attribute__((weak));
    IncidentFrame *row = &incident_frames[incident_count++ % INCIDENT_HISTORY];
    row->frame = frame;
    row->ms = ms;
    row->gap_ms = gap_ms;
    row->compiles = &mk8_perf_compiles ? atomic_load_explicit(&mk8_perf_compiles, memory_order_relaxed) : 0;
    if (!course || !*course) course = "-";
    size_t length = strnlen(course, sizeof row->course - 1);
    memcpy(row->course, course, length);
    row->course[length] = 0;
    if (atomic_load(&incident_state) != 2) return;
    bool done = ms >= incident_start + 5000;
    if (!done && incident_flush && ms < incident_flush + 1000) return;
    // Flush the prehistory immediately so a crash during the following five seconds still leaves evidence.
    char log[128];
    incident_path(log, sizeof log, "log");
    FILE *file = fopen(log, "ab");
    if (file) {
        if (incident_count - incident_written > INCIDENT_HISTORY) incident_written = incident_count - INCIDENT_HISTORY;
        while (incident_written < incident_count) {
            IncidentFrame *f = &incident_frames[incident_written++ % INCIDENT_HISTORY];
            fprintf(file, "%lld %llu %.2f %llu %s\n", (long long)f->ms - (long long)incident_start,
                    (unsigned long long)f->frame, f->gap_ms, (unsigned long long)f->compiles, f->course);
        }
        if (done) fprintf(file, "end\n");
        int failed = ferror(file);
        if (fclose(file) || failed) LOG("[incident] timeline write failed\n");
        else if (!incident_flush && menu_notice) {
            // Notify only after readback, so the notice cannot cover the reported problem.
            char notice[96];
            snprintf(notice, sizeof notice, "%s %u/3", mk8_ui_text("Registro", "Incident", "Incidente"), incident_id);
            menu_notice(notice, 2);
        }
    } else LOG("[incident] cannot append timeline\n");
    incident_flush = ms;
    if (done) atomic_store(&incident_state, incident_id == INCIDENT_LIMIT ? 3 : 0);
}
