#include <assert.h>
#include "registry.h"
#include "preferences.h"
#include "selector.h"

// The selector's menu callbacks must never run when assigning race resources.
_Thread_local uint64_t emitter;
void f_70004be370(Cpu *c) { abort(); }
void f_70008ad8e8(Cpu *c) { abort(); }
void f_700008c608(Cpu *c) { abort(); }
void f_70004694fc(Cpu *c) { abort(); }
void f_70008bf2c8(Cpu *c) { abort(); }
void f_700049ae1c(Cpu *c) { abort(); }
void f_70004c1fe0(Cpu *c) { abort(); }
void f_70004b43b4(Cpu *c) { abort(); }

static void owner(unsigned slot, unsigned player, unsigned type, unsigned pad, unsigned kind) {
    uint64_t data[72] = {0}, record = (uintptr_t)data;
    ST32(record + 0x44, type);
    ST32(record + 0x48, player);
    ST32(record + 0x4c, pad);
    ST32(record + 0x224, kind);
    variant_owner(slot, record);
}

static void check_racers(void) {
    // Guest with two local pads. Both the remote host and P1 chose the same driver.
    atomic_store(&choices[0], 2);
    atomic_store(&choices[1], 1);
    choose(0, 0, 8, 3);
    owner(0, 7, 0, 0, 0);
    owner(1, 11, 0, 1, 0);
    owner(2, 0, 1, ~0u, 2);
    assert(variant_pad(0) == 1 && variant_pad(1) == 2 && !variant_pad(2));
    assert(!race_model(0) && !selected_body(0, 8));
    assert(race_model(7) == 2 && selected_body(7, 8) == 3);
    assert(race_model(11) == 1 && !selected_body(11, 8));
    assert(!race_model(12) && !race_model(~0u));
    uint64_t sound[48] = {0};
    emitter = (uintptr_t)sound;
    variant_actor(0, 21);
    variant_actor(7, 22);
    variant_actor(11, 23);
    variant_source(21, 100);
    variant_source(22, 101);
    variant_source(23, 102);
    ST64(emitter + 0x170, 100);
    assert(!variant_voice(0, 1) && !variant_voice(2, 3 * 256 + 8));
    ST64(emitter + 0x170, 101);
    assert(variant_voice(0, 1) && variant_voice(2, 3 * 256 + 8));
    ST64(emitter + 0x170, 102);
    assert(variant_voice(0, 0) && !variant_voice(0, 1));

    // The split-screen preview can reload only P1. P2 still has a local menu
    // choice, but no race assets until a new roster assigns that controller.
    choose(1, 0, 8, 4);
    variant_begin_roster();
    owner(0, 0, 0, 0, 0);
    assert(variant_model(1) == 1 && selection(1, 0, 8) == 4);
    assert(!race_model(1) && !selected_body(1, 8) && !variant_voice(0, 0));
    assert(!variant_model(4) && !selection(~0u, 0, 8));

    // A smaller room after reconnecting. The local driver is now first.
    variant_begin_roster();
    owner(0, 0, 0, 0, 0);
    owner(1, 1, 1, 0, 2);
    assert(!race_model(7) && !race_model(11) && !variant_pad(1));
    assert(race_model(0) == 2 && selected_body(0, 8) == 3);
    assert(!race_model(1) && !selected_body(1, 8));
    ST64(emitter + 0x170, 101);
    variant_source(0, 101);
    assert(!variant_voice(0, 1));
    variant_actor(0, 31);
    assert(!variant_voice(0, 1));

    // Ghost in model slot zero, live controller in slot one. Invalid and
    // non-local records never get a variant even if they contain a pad index.
    variant_begin_roster();
    owner(0, 1, 1, ~0u, 3);
    owner(1, 0, 0, 0, 0);
    assert(!variant_pad(0) && variant_pad(1) == 1 && !race_model(1) && race_model(0) == 2);
    owner(2, 2, 1, 0, 0);
    owner(3, 3, 0, 0, 2);
    owner(4, 4, 0, 4, 0);
    owner(5, 12, 0, 1, 0);
    owner(6, 6, 0, 1, 1);
    variant_owner(7, 0);
    variant_owner(8, 3);
    for (unsigned i = 2; i < 12; i++)
        assert(!variant_pad(i) && !race_model(i));
    emitter = 0;
}

static _Bool mounted;
_Bool mk8_variant_overlay(void) {
    return mounted;
}

int main(int argc, char **argv) {
    assert(argc == 3);
    unsigned drivers = atoi(argv[1]), thumbs = atoi(argv[2]);
    assert(!variants_enabled());
    mounted = 1;
    assert(variants_enabled() == (drivers != 0));
    assert(variant_icon_slots(0) == 2 * drivers);
    assert(variant_icon_slots(1) == drivers + thumbs);
    for (unsigned n = 1; n <= 9; n++) {
        unsigned selected = 0;
        for (unsigned cell = 0; cell < columns(n) * lines(n); cell++) {
            unsigned index = grid_index(n, cell);
            assert(grid_index(n, index) == cell);
            if (index < n)
                assert(index == selected++);
        }
        assert(selected == n);
        if (n == 4 || n == 7)
            assert(grid_index(n, n) == n - 1);
    }
    if (variants_enabled()) {
        assert(variants()->h.drivers == drivers && !strcmp(registry[1].model, "Luigi"));
        remember(&prefs.drivers[0][1], pack_key(registry[1].token));
        check_racers();
    }

    char name[64] = "tc_Chara_GoldMario^l.bntx";
    assert(variant_icon_name(name, sizeof name, "AnimalGirlA"));
    assert(!strcmp(name, "tc_Chara_AnimalGirlA^l.bntx"));
    assert(variant_icon_name(name, sizeof name, "SplatoonGirl02"));
    assert(!strcmp(name, "tc_Chara_SplatoonGirl02^l.bntx"));
    assert(!variant_icon_name(name, 16, "XYZ"));
    char large[65];
    memset(large, 'x', sizeof large - 1);
    large[64] = 0;
    assert(!variant_icon_name(name, sizeof name, large));
    assert(!strcmp(name, "tc_Chara_SplatoonGirl02^l.bntx"));
    memset(name, 'x', sizeof name);
    assert(!variant_icon_name(name, sizeof name, "XYZ"));
    return 0;
}
