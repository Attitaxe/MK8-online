#include "kernel.h"
#include "platform.h"
#include "settings.h"

#include "../support/race_rules.h"

extern int mk8_8p_trace(void);

bool mk8_split_race_full_speed(void) {
    bool normal_full_rate = mk8_split_screen_60fps_enabled();
    bool eight_players = mk8_eight_players() != 0;
    // 3-8 players: every view at 60 only with the split-screen 60 FPS setting. Off, the game keeps its 30 FPS
    // cadence (5-8 players: views 1-4 and 5-8 alternate), which holds full game speed on slower machines.
    if (!normal_full_rate) return false;
    uint64_t rules = race_rules(HEAP_BASE + kernel_heap_size());
    if (!rules) return false;
    uint32_t players = race_local_players(rules);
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
    uint64_t rules = race_rules(HEAP_BASE + kernel_heap_size());
    if (!rules) return views;
    uint32_t players = race_local_players(rules);
    return players && players <= views ? players : views;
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
        !views || views > 8 || (interval != 1 && interval != 2) || !race_rules(HEAP_BASE + kernel_heap_size())) {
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
