#include "kernel.h"
#include "platform.h"
#include "settings.h"

static bool heap_object(uint64_t address, uint64_t size, uint64_t end) {
    return !(address & 7) && address >= HEAP_BASE && address < end && size <= end - address;
}

extern int mk8_eight_players(void);
extern int mk8_8p_trace(void);

static uint64_t race_rules(void) {
    uint64_t root = LD64(MAIN_BASE + 0x1358c70);
    if (root != MAIN_BASE + 0x133ebd0) return 0;
    uint64_t end = HEAP_BASE + kernel_heap_size();
    uint64_t node = LD64(root + 0x20);
    if (!heap_object(node, 0x10, end)) return 0;
    uint64_t scene = LD64(node + 8);
    if (!heap_object(scene, 0x188, end) || LD32(scene + 0x184) != 4) return 0;
    uint64_t context = LD64(root + 0x28);
    if (!heap_object(context, 0x248, end)) return 0;
    uint64_t config = LD64(context + 0x240);
    if (!heap_object(config, 0x18, end)) return 0;
    uint64_t rules = LD64(config + 0x10);
    if (!heap_object(rules, 0x1a0, end)) return 0;
    return rules;
}

static uint32_t race_players(void) {
    uint64_t rules = race_rules();
    // Same two count fields as MK8's race-rules accessor at main+0x86f154.
    return rules ? LD32(rules + (LD32(rules + 8) == 4 ? 0x19c : 0x188)) : 0;
}

bool mk8_split_race_full_speed(void) {
    bool normal_full_rate = mk8_split_screen_60fps_enabled();
    bool eight_players = mk8_eight_players() != 0;
    // 3-8 players: every view at 60 only with the split-screen 60 FPS setting. Off, the game keeps its 30 FPS
    // cadence (5-8 players: views 1-4 and 5-8 alternate), which holds full game speed on slower machines.
    if (!normal_full_rate) return false;
    uint32_t players = race_players();
    // 5-8 players follow the same preference as 3-4: the game's own cadence (each view at 30) unless split-screen
    // 60 fps is on. Full rate for 8 views cost the Steam Machine ~45 fps and 75% game speed.
    if (eight_players && normal_full_rate && players >= 5 && players <= 8) {
        if (mk8_8p_trace()) {
            static unsigned logged;
            unsigned bit = 1u << players;
            if (!(__atomic_fetch_or(&logged, bit, __ATOMIC_RELAXED) & bit))
                LOG("[mk8:8p] full-rate original-view cadence selected for %u players\n", players);
        }
        return true;
    }
    return normal_full_rate && (players == 3 || players == 4);
}

// Views with a player in them. The renderer keeps four view slots even in a solo race; an empty slot has no cached
// image, so a doubled cadence would mark it "draw" on every off turn and render views nobody sees. Only views below
// this count take the reduced cadence; the others keep the game's own state.
static uint32_t skip_views;

static uint32_t race_screens(uint32_t views) {
    uint32_t players = race_players();
    return players && players <= views ? players : views;
}

static uint64_t sample_ns;
static unsigned view_players, view_tenths, view_target;

unsigned mk8_view_rate(unsigned *tenths, unsigned *target) {
    uint64_t when = __atomic_load_n(&sample_ns, __ATOMIC_ACQUIRE);
    if (!when || plat_now_ns() - when >= 2000000000ull) return 0;
    *tenths = __atomic_load_n(&view_tenths, __ATOMIC_RELAXED);
    *target = __atomic_load_n(&view_target, __ATOMIC_RELAXED);
    return __atomic_load_n(&view_players, __ATOMIC_RELAXED);
}

// Count the scheduler's final decisions on the game thread, excluding unused view slots.
void mk8_frame_views(uint32_t views, unsigned interval, unsigned fresh) {
    static uint64_t start, previous;
    static unsigned seats, period, ticks, updates;
    unsigned players = race_players();
    if (!players || players > views || views > 8 || (interval != 1 && interval != 2)) return;
    uint64_t now = plat_now_ns();
    if (players != seats || interval != period || now - previous >= 2000000000ull) {
        seats = players;
        period = interval;
        ticks = updates = 0;
        start = previous = now;
        __atomic_store_n(&sample_ns, 0, __ATOMIC_RELEASE);
        return;
    }
    previous = now;
    updates += __builtin_popcount(fresh & ((1u << players) - 1));
    ++ticks;
    if (now - start < 1000000000ull) return;
    double seconds = (now - start) / 1e9;
    double hz = updates / (players * seconds);
    __atomic_store_n(&view_players, players, __ATOMIC_RELAXED);
    __atomic_store_n(&view_tenths, (unsigned)(10 * hz + 0.5), __ATOMIC_RELAXED);
    __atomic_store_n(&view_target, 60 / interval, __ATOMIC_RELAXED);
    __atomic_store_n(&sample_ns, now, __ATOMIC_RELEASE);
    LOG("[mk8:views] %u players, target %u Hz, %.1f Hz per view, %u/%u fresh in %.3f s\n",
        players, 60 / interval, hz, updates, ticks * players, seconds);
    ticks = updates = 0;
    start = now;
}

int mk8_frame_skip_view(uint32_t index) {
    return index < __atomic_load_n(&skip_views, __ATOMIC_RELAXED);
}

unsigned mk8_frame_skip_cadence(uint64_t scheduler, uint32_t views, unsigned interval) {
    // Called by the race renderer's scheduler on the game thread.
    static uint64_t previous, active_scheduler, probe_at;
    static unsigned late, active_interval;
    static unsigned samples, misses, window_ns;
    static uint32_t active_views;
    static bool reduced;
    if (!__atomic_load_n(&g_settings.frame_skipping, __ATOMIC_RELAXED) ||
        !views || views > 8 || (interval != 1 && interval != 2) || !race_rules()) {
        active_scheduler = 0;
        return 0;
    }

    const uint64_t now = plat_now_ns();
    const uint64_t elapsed = now - previous;
    previous = now;
    if (scheduler != active_scheduler || interval != active_interval || views != active_views ||
        elapsed > 100000000 || elapsed < 2000000) {
        active_scheduler = scheduler;
        active_interval = interval;
        active_views = views;
        samples = misses = window_ns = 0;
        late = 0;
        reduced = false;
        return 0;
    }

    if (reduced) {
        if (now < probe_at) return interval * 2;
        // Try the normal cadence again once reduced views have had time to clear the backlog.
        late = 0;
        reduced = false;
        return 0;
    }

    // Ignore a single missed frame and allow for a little jitter around 16.67 ms.
    if (elapsed > 18000000) ++late;
    else if (late) --late;
    // Alternating slow and fast frames can cancel every late vote at 50 Hz.
    // Cap individual stalls so one hitch cannot dominate the average.
    window_ns += elapsed > 25000000 ? 25000000u : (unsigned)elapsed;
    misses += elapsed > 18000000;
    if (++samples < 8 && late < 4) return 0;
    bool behind = late >= 4 || (misses >= 4 && window_ns > 8 * 18000000);
    samples = misses = window_ns = 0;
    if (!behind) return 0;
    reduced = true;
    probe_at = now + 2000000000ull;
    __atomic_store_n(&skip_views, race_screens(views), __ATOMIC_RELAXED);
    return interval * 2;
}
