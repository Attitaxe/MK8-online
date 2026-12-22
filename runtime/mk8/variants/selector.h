#include <stdatomic.h>
#include "cpu.h"
void f_70004be370(Cpu *c);

// Registry IDs identify resources only. Stock driver and color IDs stay in game data.
int registered(unsigned id) {
    return id < 52 && registry[id].model[0] != 0;
}
static _Thread_local struct Slot {
    uint64_t panel;
    unsigned seated, focused, open, before, label, gold, wide, offset, total, committed, press[2];
} slots[4];
static atomic_uint paging[4], shoulders[4], held[4];
void driver_input(unsigned i, uint64_t state) {
    if (i >= 4 || !state)
        return;
    unsigned b = LD32(state + 8) & 0xc0, down = b & ~atomic_exchange(&held[i], b);
    if (atomic_load(&paging[i])) {
        if (down)
            atomic_store(&shoulders[i], down);
        ST32(state + 8, LD32(state + 8) & ~0xc0u);
    }
}
// Zero means stock, including for the driver whose ID is zero.
static atomic_uint choices[4], menu_pick[52];
// A replay may retain slot 0 and load the live P1 kart into slot 1.
// Models are loaded local-first. The HUD, actor table and lights use the room's racer order.
static atomic_uint model_pad[12], race_pad[12];
static _Atomic uint64_t positions[4], actors[4];
unsigned variant_pad(unsigned slot) {
    return slot < 12 ? atomic_load(&model_pad[slot]) : 0;
}
static unsigned race_seat(unsigned player) {
    return player < 12 ? atomic_load(&race_pad[player]) - 1u : ~0u;
}
// Offline, LAN and internet all use the 4.0.1 race roster. A local human
// needs a controller and local kart settings, regardless of the room order.
unsigned variant_record_pad(uint64_t record, unsigned *player) {
    if (!record || (record & 7))
        return 0;
    unsigned racer = LD32(record + 0x48);
    if (player)
        *player = racer;
    if (racer >= 12 || LD32(record + 0x44) || LD32(record + 0x224))
        return 0;
    unsigned pad = LD32(record + 0x4c);
    return pad < 4 ? pad + 1 : 0;
}
void variant_begin_roster(void) {
    // Empty slots are skipped by the loader. Never carry an owner into a new race.
    for (unsigned i = 0; i < 12; i++) {
        atomic_store(&model_pad[i], 0);
        atomic_store(&race_pad[i], 0);
    }
    for (unsigned i = 0; i < 4; i++) {
        atomic_store(&positions[i], 0);
        atomic_store(&actors[i], 0);
    }
}
void variant_owner(unsigned slot, uint64_t record) {
    if (slot >= 12)
        return;
    unsigned player = ~0u, local = variant_record_pad(record, &player);
    atomic_store(&model_pad[slot], local);
    if (player < 12)
        atomic_store(&race_pad[player], local);
    const char *trace = getenv("MK8_TRACE_PADS");
    if (trace && *trace == '1' && player < 12)
        fprintf(stderr, "[variants] model=%u racer=%u type=%u kind=%u local=%u\n", slot, player,
                LD32(record + 0x44), LD32(record + 0x224), local);
}
// The race audio system queues sounds and plays them later on a different thread.
// Bind the source when the kart first registers its positional sound.
_Thread_local uint64_t kart_actor;
void variant_actor(unsigned player, uint64_t actor) {
    if (!player)
        for (unsigned i = 0; i < 4; i++) {
            atomic_store(&positions[i], 0);
            atomic_store(&actors[i], 0);
        }
    unsigned seat = race_seat(player);
    if (seat >= 4)
        return;
    atomic_store(&positions[seat], 0);
    atomic_store(&actors[seat], actor);
}
void variant_source(uint64_t actor, uint64_t pos) {
    if (!actor)
        return;
    for (unsigned i = 0; i < 4; i++)
        if (actor == atomic_load(&actors[i]) && pos && !atomic_load(&positions[i])) {
            atomic_store(&positions[i], pos);
        }
}

static atomic_uint enabled[4], modal[4], keys[4], revision[4];
static atomic_uint assigned[4][3][41];
static struct Vehicle {
    unsigned committed, kind, part, cursor, flags, missing, phase, reveal;
    uint64_t slot;
    char hint[20], page[24];
} vehicle[4];
// Menus supply the controller directly, even when only P1's preview is reloading.
// Race callers resolve the controller from a validated roster entry first.
static unsigned selection(unsigned i, unsigned k, unsigned id) {
    return i < 4 && k < 3 && id < 41 ? atomic_load(&assigned[i][k][id]) : 0;
}
unsigned selected_body(unsigned player, unsigned id) {
    return selection(race_seat(player), 0, id);
}
static void choose(unsigned i, unsigned k, unsigned id, unsigned uid) {
    if (atomic_exchange(&assigned[i][k][id], uid) != uid)
        atomic_fetch_add(&revision[i], 1);
}
unsigned vehicle_change(unsigned i) {
    return atomic_load(&revision[i]);
}
void vehicle_path(unsigned i, unsigned k, char *path) {
    if (i >= 4 || k >= 3 || !path)
        return;
    for (unsigned j = 0; j < variants()->h.aliases; j++) {
        unsigned u = paths[j].uid;
        if (fleet[u].kind == k && selection(i, k, fleet[u].id) == u && !strcmp(path, paths[j].base)) {
            strcpy(path, paths[j].alias);
            return;
        }
    }
}
// Read the descriptor that actually loaded, even if the user has moved on.
unsigned vehicle_key(uint64_t desc, unsigned k, unsigned id) {
    if (!desc || (desc & 7) || k >= 3 || id >= 41 || !variants()->h.vehicles)
        return id;
    static const int offsets[] = {0x88, 0xe0, 0x138};
    const char *path = (const char *)LD64(desc + offsets[k] + 8);
    if (!path)
        return id;
    for (unsigned j = 0; j < variants()->h.aliases; j++) {
        unsigned u = paths[j].uid;
        if (fleet[u].kind == k && fleet[u].id == id && !strcmp(path, paths[j].alias))
            return id | (u << 16);
    }
    return id;
}
static void vehicle_reset(unsigned i, unsigned choice) {
    for (unsigned j = 1; j <= variants()->h.vehicles; j++)
        choose(i, fleet[j].kind, fleet[j].id, 0);
    if (slots[i].seated) {
        read_preferences();
        for (unsigned j = 1; j <= variants()->h.vehicles; j++) {
            const struct Part *part = &fleet[j];
            if (prefs.parts[i][part->kind][part->id] == pack_key(part->token))
                choose(i, part->kind, part->id, j);
        }
    }
    unsigned pair = choice ? registry[choice - 1].paired : 0;
    if (pair)
        choose(i, 0, fleet[pair].id, pair);
    atomic_store(&enabled[i], 0);
    atomic_store(&modal[i], 0);
    atomic_store(&keys[i], 0);
    vehicle[i] = (struct Vehicle){0};
}
// NpadState, after polling, before the game's edge detection. Swallow held
// controls through release so confirming a variant cannot also select tires.
void kart_input(unsigned i, uint64_t s) {
    static unsigned last[4], block[4];
    unsigned b = LD32(s + 8), down = b & ~last[i];
    last[i] = b;
    if (!b)
        block[i] = 0;
    if (atomic_load(&enabled[i]) && (atomic_load(&modal[i]) || (down & 4))) {
        atomic_fetch_or(&keys[i], down);
        block[i] = 1;
    }
    if (block[i]) {
        ST64(s + 8, 0);
        ST64(s + 16, 0);
        ST64(s + 24, 0);
    }
}

int variant_voice(int menu, unsigned id) {
    if (menu == 1)
        return atomic_load(&menu_pick[registry[id].driver]) == id + 1;
    extern _Thread_local uint64_t emitter;
    uint64_t pos = emitter ? LD64(emitter + 0x170) : 0;
    for (int i = 0; i < 4; i++)
        if (pos && pos == atomic_load(&positions[i]))
            return menu == 2 ? selection(i, 0, id & 255) == (id >> 8) : atomic_load(&choices[i]) == id + 1;
    return 0;
}
static _Thread_local uint64_t page, win[4];
int variant_model(unsigned index) {
    return index < 4 ? atomic_load(&choices[index]) : 0;
}
int race_model(unsigned player) {
    return variant_model(race_seat(player));
}
// Native shared tiles use one family ID for confirmation and a separate
// costume value. Resources and stats belong to the concrete driver.
static unsigned family(unsigned id) {
    switch (id) {
    case 37:
        return 13;
    case 43:
        return 31;
    case 36:
        return 32;
    case 42:
        return 41;
    default:
        return id;
    }
}
unsigned focus_id(unsigned i) {
    return family(slots[i].focused - 1);
}
static unsigned originals(unsigned i) {
    switch (focus_id(i)) {
    case 4:
    case 16:
    case 44:
        return 9;
    case 41:
        return 6;
    case 31:
    case 32:
        return 2;
    default:
        return 1 + slots[i].gold;
    }
}
static int offered(unsigned seat, unsigned k) {
    return registry[k].model[0] && family(registry[k].driver) == focus_id(seat) &&
           (registry[k].driver != 37 || slots[seat].gold);
}
static unsigned option(unsigned i, unsigned index) {
    if (index < originals(i))
        return 0;
    index -= originals(i);
    const struct Catalog *db = variants();
    for (unsigned j = 0; j < db->h.drivers; j++) {
        unsigned k = db->order[j];
        if (offered(i, k) && !index--)
            return k + 1;
    }
    return 0;
}
static unsigned color_index(unsigned index) {
    return (index % 3) * 3 + index / 3;
}
static unsigned native_choice(unsigned i, unsigned pos, unsigned uid) {
    if (!uid)
        return originals(i) == 9 ? color_index(pos) : pos;
    const struct Entry *v = &registry[uid - 1];
    switch (v->driver) {
    case 13:
        return slots[i].gold;
    case 31:
    case 36:
        return 1;
    case 42:
        return 3 + v->color;
    default:
        return v->color;
    }
}
static unsigned count_here(unsigned i) {
    unsigned left = slots[i].total - slots[i].offset;
    return left > 9 ? 9 : left;
}
static unsigned columns(unsigned n) {
    return n < 3 ? n : 3;
}
static unsigned lines(unsigned n) {
    return (n + 2) / 3;
}
// Swap a lone last option with the empty middle cell so vertical input follows the artwork.
static unsigned grid_index(unsigned n, unsigned cell) {
    if (n == 4 || n == 7) {
        if (cell == n - 1)
            return n;
        if (cell == n)
            return n - 1;
    }
    return cell;
}
const char *picker_icon(unsigned i, unsigned index) {
    static _Thread_local char icon[24];
    unsigned pos = slots[i].offset + index, uid = option(i, pos);
    if (uid)
        return registry[uid - 1].tag;
    unsigned id = focus_id(i), n = native_choice(i, pos, 0);
    if (id == 31)
        return n ? "Link" : "LinkBotw";
    if (id == 32)
        return n ? "AnimalGirlA" : "AnimalBoyA";
    if (id == 41 || originals(i) == 9) {
        const char *base = id == 4    ? "Yoshi"
                           : id == 16 ? "Heyho"
                           : id == 44 ? "Catherine"
                           : n < 3    ? "SplatoonGirl"
                                      : "SplatoonBoy";
        snprintf(icon, sizeof icon, "%s%02u", base, id == 41 ? n % 3 : n);
        return icon;
    }
    if (id == 13)
        return slots[i].gold && !pos ? "GoldMario" : "MetalMario";
    return registry[focus_id(i)].ui;
}
int model_path(unsigned player, unsigned id, char *path) {
    unsigned uid = variant_model(player);
    if (!uid || registry[uid - 1].driver != id)
        return 0;
    const struct Entry *v = &registry[uid - 1];
    if (!strcmp(path, v->stock))
        strcpy(path, v->alias);
    else if (v->suit[0] && !strcmp(path, v->suit))
        strcpy(path, v->alt_suit);
    else
        return 0;
    return uid;
}
void paint_path(unsigned id, const char *model, char *path) {
    if (!model || !path || !registered(id))
        return;
    for (unsigned k = 0; k < 255; k++) {
        const struct Entry *v = &registry[k];
        if (!v->model[0] || v->driver != id ||
            (strcmp(model, v->alias) && (!v->alt_suit[0] || strcmp(model, v->alt_suit))))
            continue;
        if (v->texture && !strncmp(path, "DriverTex/", 10) && !strncmp(path + 10, v->model, strlen(v->model)) &&
            !strncmp(path + 10 + strlen(v->model), "_Tex", 4)) {
            sprintf(path, "DriverTex/%s_Tex%02u.bfres", v->tag, v->color);
            return;
        }
        for (unsigned j = 0; j < 28; j++)
            if (v->parts[j][0] && !strcmp(path, v->parts[j])) {
                strcpy(path, v->swaps[j]);
                break;
            }
        return;
    }
}
const char *icon_tag(const char *name, unsigned choice) {
    if (!name)
        return NULL;
    const char *id;
    if (!strncmp(name, "tc_Chara_", 9))
        id = name + 9;
    else if (!strncmp(name, "tc_MapChara_", 12))
        id = name + 12;
    else if (!strncmp(name, "tc_edChara_", 11))
        id = name + 11;
    else
        return NULL;
    if (!choice || choice > 255 || !registry[choice - 1].model[0])
        return NULL;
    const struct Entry *r = &registry[choice - 1];
    size_t n = strlen(r->ui);
    // The preloader can request only the first color in a family.
    if ((r->driver == 4 || r->driver == 16 || r->driver == 44 || family(r->driver) == 41) && n > 2 &&
        !strncmp(id, r->ui, n - 2) && !strcmp(id + n - 2, "00^l.bntx"))
        return r->tag;
    return !strncmp(id, r->ui, n) && !strcmp(id + n, "^l.bntx") ? r->tag : NULL;
}
const void *result_name(unsigned player, const uint16_t *name) {
    unsigned choice = race_model(player);
    if (!choice || !name)
        return NULL;
    const struct Entry *v = &registry[choice - 1];
    unsigned j = 0;
    while (name[j] && name[j] == v->name[j])
        ++j;
    return name[j] == v->name[j] ? v->label : NULL;
}
static void variant_leave(void) {
    // Three players use four panels. A seat without a focused driver must not dress an AI kart.
    if (page)
        for (unsigned i = 0; i < 4; i++)
            if (!slots[i].seated) {
                atomic_store(&choices[i], 0);
                vehicle_reset(i, 0);
            }
    for (unsigned j = 0; j < 4; j++) {
        atomic_store(&paging[j], 0);
        atomic_store(&shoulders[j], 0);
    }
    page = 0;
    memset(win, 0, sizeof win);
    memset(slots, 0, sizeof slots);
}
static void variant_focus(uint64_t p, uint64_t e) {
    unsigned id = LD32(e + 8), type = LD32(e + 40), seat = LD32(e + 44);
    if (seat >= 4 || id >= 48 || type > 1 || !LD64(e) || LD64(e + 16) == p + 0x8d0)
        return;
    unsigned seats = LD32(p + 0x8c0), layout = LD32(p + 232);
    if (seat >= seats ||
        !((seats == 1 && layout == 0x2c) || (seats == 2 && layout == 0x2d) || (seats == 4 && layout == 0x2e)))
        return;
    if (p != page) {
        variant_begin_roster();
        for (unsigned j = 0; j < seats; j++)
            atomic_store(&model_pad[j], j + 1);
        for (unsigned j = seats; j < 4; j++)
            atomic_store(&choices[j], 0);
        variant_leave();
        page = p;
        for (unsigned j = 0; j < 4; j++)
            vehicle_reset(j, variant_model(j));
    }
    uint64_t item = LD64(p + 0x740 + id * 8);
    struct Slot *s = &slots[seat];
    s->seated = 1;
    unsigned driver = (type == 0 && item) ? LD32(item + 0x3cc) : ~0u;
    s->focused = 0;
    for (unsigned j = 0; j < 52; j++)
        if (registered(j) && family(j) == family(driver)) {
            s->focused = j + 1;
            break;
        }
    s->label = 0;
    unsigned prev = variant_model(seat);
    if (!prev || focus_id(seat) != family(registry[prev - 1].driver)) {
        atomic_store(&choices[seat], 0);
        vehicle_reset(seat, 0);
    }
}

void variant_init(uint64_t panel, int seat) {
    struct Slot *s = &slots[seat];
    s->panel = panel;
    s->before = LD32(panel + 0x374);
    unsigned current = variant_model(seat);
    read_preferences();
    uint64_t stored = prefs.drivers[seat][focus_id(seat)];
    s->committed = s->gold && s->before == 1;
    s->total = originals(seat);
    const struct Catalog *db = variants();
    for (unsigned j = 0; j < db->h.drivers; j++) {
        unsigned k = db->order[j];
        if (!offered(seat, k))
            continue;
        if (current == k + 1 || (!current && stored == pack_key(registry[k].token))) {
            s->committed = s->total;
        }
        s->total++;
    }
    s->offset = s->committed / 9 * 9;
    ST32(panel + 0x374, s->committed % 9);
}
int variant_window(uint64_t w) {
    if (!page || !w || LD64(w + 0x1d8) != page || LD32(w + 0x2a0) != 5)
        return -1;
    unsigned i = LD32(w + 0x1e8);
    return i < 4 && w == win[i] && slots[i].focused ? (int)i : -1;
}
int driver_grid(uint64_t layout) {
    if (!page || !layout)
        return -1;
    for (unsigned i = 0; i < 4; i++)
        if (slots[i].panel == layout && variant_window(win[i]) == (int)i && LD64(win[i] + 0x1d0) == layout &&
            LD32(layout + 0x2d0) == 5 && slots[i].total && LD32(layout + 0xb8) >= 3 && LD32(layout + 0xbc) >= 3 &&
            LD64(layout + 0xc0))
            return i;
    return -1;
}
void center_row(uint64_t layout, unsigned row, unsigned col, void *x) {
    if (!row || row > 2)
        return;
    int i = driver_grid(layout);
    if (i < 0)
        return;
    unsigned n = count_here(i);
    if (n % 3 && row == n / 3) {
        float step, pos;
        memcpy(&step, (void *)(layout + 0x2e0), 4);
        memcpy(&pos, x, 4);
        // Native disabled cells still draw a placeholder outline. Keep it outside the window.
        if (grid_index(n, row * 3 + col) >= n)
            pos = -4096.f;
        else if (n % 3 == 2)
            pos += step * 0.5f;
        memcpy(x, &pos, 4);
    }
}
void grid_bounds(uint64_t panel, uint64_t start, uint64_t size) {
    int i = driver_grid(panel);
    if (i < 0)
        return;
    unsigned n = count_here(i);
    float step[2];
    memcpy(step, (void *)(panel + 0x2e0), 8);
    float extent[2] = {step[0] * columns(n), step[1] * lines(n)};
    float origin[2] = {-extent[0] / 2, extent[1] / 2};
    memcpy((void *)size, extent, 8);
    memcpy((void *)start, origin, 8);
}
void grid_cells(Cpu *c) {
    uint64_t layout = c->x[19];
    int i = driver_grid(layout);
    if (i < 0)
        return;
    unsigned n = count_here(i), cols = columns(n), rows = lines(n);
    for (unsigned j = 0; j < cols * rows; j++) {
        uint64_t cell = LD64(layout + 0xc0) + 0x18 * (j % cols + j / cols * LD32(layout + 0xb8));
        unsigned index = grid_index(n, j);
        ST8(cell + 10, 0);
        ST8(cell + 11, index >= n);
        ST8(cell + 12, index < n);
        ST64(cell + 16, index);
    }
    c->x[1] = cols;
    c->x[2] = rows;
}
void pick_variant(uint64_t w, unsigned index, uint64_t native) {
    int i = variant_window(w);
    if (i < 0 || index >= count_here(i))
        return;
    unsigned pos = slots[i].offset + index, choice = option(i, pos);
    slots[i].committed = pos;
    unsigned value = native_choice(i, pos, choice);
    // 4.0.1 per-player costume fields at +2014 through +2074, relative to +2034.
    switch (focus_id(i)) {
    case 4:
        ST32(native - 0x20, value);
        break;
    case 16:
        ST32(native - 0x10, value);
        break;
    case 13:
        if (slots[i].gold)
            ST32(native, value);
        break;
    case 41:
        ST32(native + 0x10, value);
        break;
    case 31:
        ST32(native + 0x20, value);
        break;
    case 44:
        ST32(native + 0x30, value);
        break;
    case 32:
        ST32(native + 0x40, value);
        break;
    }
    remember(&prefs.drivers[i][focus_id(i)], choice ? pack_key(registry[choice - 1].token) : 0);
    vehicle_reset(i, choice);
    atomic_store(&choices[i], choice);
    for (unsigned j = 0; j < 52; j++)
        if (registered(j) && family(j) == focus_id(i))
            atomic_store(&menu_pick[j], choice);
}
void f_70008ad8e8(Cpu *c);
static uint64_t variant_show(Cpu *c, uint64_t layout, const char *name, unsigned visible) {
    Cpu saved = *c;
    c->sp -= 64;
    ST64(c->sp, LD64(0x70012f9e28ull) + 16);
    ST64(c->sp + 8, c->sp + 16);
    memcpy((char *)c->sp + 16, name, strlen(name) + 1);
    c->x[0] = layout + 0x30;
    c->x[1] = c->sp;
    f_70008ad8e8(c);
    uint64_t pane = c->x[0];
    *c = saved;
    if (pane && visible <= 1)
        ST8(pane + 0x58, (LD8(pane + 0x58) & ~1u) | !!visible);
    return pane;
}

// Both kinds of popup animate their own 1280x720 parent panes.
static int popup_scale(uint64_t pane, float scale) {
    if (!pane || (pane & 7) || LD32(pane + 0x50) != 0x44a00000u || LD32(pane + 0x54) != 0x44340000u)
        return 0;
    memcpy((void *)(pane + 0x48), &scale, 4);
    memcpy((void *)(pane + 0x4c), &scale, 4);
    ST8(pane + 0x58, LD8(pane + 0x58) | 0x10);
    return 1;
}
static void page_controls(Cpu *c, uint64_t layout, unsigned i, int visible, int reset) {
    // Press, hold, then spring back on release. L and R can animate independently.
    static const float scale[] = {1.f, .9f, .78f, .74f, .83f, .99f, 1.12f, 1.09f, 1.04f, 1.f};
    for (unsigned side = 0; side < 2; side++) {
        unsigned *step = &slots[i].press[side];
        if (reset)
            *step = 0;
        else if (!*step)
            continue;
        char name[20];
        snprintf(name, sizeof name, "N_DriverPage%u%u", i, side);
        uint64_t pane = variant_show(c, layout, name, visible);
        if (!popup_scale(pane, scale[*step])) {
            *step = 0;
            continue;
        }
        if (*step == 3 && (atomic_load(&held[i]) & (64u << side)))
            continue;
        if (*step && ++*step == sizeof scale / sizeof *scale)
            *step = 0;
    }
}
// The frame belongs to this window. Restore the native scale on dismissal.
static void grid_frame(Cpu *c, uint64_t layout, unsigned i, int active) {
    unsigned total = active ? slots[i].total : 0;
    if (!slots[i].wide && total <= 2)
        return;
    page_controls(c, layout, i, total > 9, 1);
    uint64_t frame = variant_show(c, layout, "W_FrameSh_Frame_W_01", 2);
    if (!frame || (frame & 7) || LD32(frame + 0x50) != 0x43870000u || LD32(frame + 0x54) != 0x43480000u)
        return;
    float scale[2] = {total > 2 ? 375.f / 270.f : 1.f, total > 6 ? 1.67f : total > 3 ? 1.3f : 1.f};
    memcpy((void *)(frame + 0x48), scale, 8);
    slots[i].wide = total > 2;
}
void f_700008c608(Cpu *);
static void menu_sound(Cpu *c, uint64_t cue) {
    Cpu saved = *c;
    c->x[0] = cue;
    c->x[1] = 0x7000ed8620ull; // SE_SYS_MENU_UI
    c->x[2] = c->x[3] = c->x[4] = 0;
    f_700008c608(c);
    *c = saved;
}
#define CURSOR_CUE 0x7000ed87a1ull
void f_70004694fc(Cpu *);
static void turn_page(Cpu *c, uint64_t layout, unsigned i, unsigned key) {
    struct Slot *s = &slots[i];
    unsigned pages = (s->total + 8) / 9;
    s->offset = ((s->offset / 9 + (key & 64 ? pages - 1 : 1)) % pages) * 9;
    ST32(layout + 0x374, 0);
    Cpu saved = *c;
    c->sp -= 64;
    ST32(c->sp, 5);
    c->x[0] = layout;
    c->x[1] = c->sp;
    c->x[2] = LD32(page + 0x8c0);
    c->x[3] = i;
    c->x[30] = 0x70004b2e78ull;
    f_70004694fc(c);
    *c = saved;
    s->press[key & 64 ? 0 : 1] = 1;
    menu_sound(c, CURSOR_CUE);
    s->label = 0;
}
void f_70008bf2c8(Cpu *);
void f_700049ae1c(Cpu *);
void f_70004c1fe0(Cpu *);
static unsigned panel_id(uint64_t p, unsigned i, unsigned kind) {
    uint64_t a = p + 0x3d0 + kind * 16;
    if (LD32(a) != LD32(p + 0x39c) || !LD64(a + 8))
        return ~0u;
    uint64_t col = LD64(LD64(a + 8) + 8 * i);
    if (!col)
        return ~0u;
    unsigned ix = LD32(col + 0x11c), n = LD32(col + 0xcc);
    return ix < n && n <= LD32(col + 0xbc) && LD32(col + 0xb8) == 1 && LD64(col + 0xc0)
               ? LD32(LD64(col + 0xc0) + ix * 16)
               : ~0u;
}
// Match 4.0.1 pane scale and alpha setters 8ae020 / 8ae048 on our own containers only.
static int reveal_pane(Cpu *c, uint64_t layout, const char *name, float t) {
    uint64_t pane = variant_show(c, layout, name, t > 0);
    if (!popup_scale(pane, 1.f - .17f * (1.f - t) * (1.f - t)))
        return 0;
    ST8(pane + 0x59, (unsigned)(255.f * t * (2.f - t) + .5f));
    ST8(pane + 0x58, LD8(pane + 0x58) | 0x12);
    return 1;
}
static void kart_tick(Cpu *c) {
    if (!variants()->h.vehicles)
        return;
    uint64_t p = c->x[0];
    unsigned count = LD32(p + 0x39c);
    if (count > 4 || !count || LD32(p + 0x3c0) != count || !LD64(p + 0x3c8))
        return;
    for (unsigned i = 0; i < count; i++) {
        struct Vehicle *v = &vehicle[i];
        uint64_t slot = LD64(LD64(p + 0x3c8) + 8 * i);
        if (!slot || !LD64(slot + 16))
            continue;
        unsigned live = LD32(p + 0x120) == 4 && (count == 1 || LD32(p + 0x460 + i * 8) == 1);
        uint64_t nav = LD64(p + 0x1b0), current = 0;
        if (nav && live) {
            unsigned k = LD32(nav + 0x30 + 32 * i);
            if (k < LD32(nav + 0x10) && LD64(nav + 0x18))
                current = LD64(LD64(nav + 0x18) + 8 * k);
        }
        unsigned kind = current ? LD32(current + 0x18) : 3;
        unsigned part = kind < 3 ? panel_id(p, i, kind) : ~0u;
        unsigned options[129] = {0}, n = 1;
        for (unsigned j = 1; j <= variants()->h.vehicles; j++)
            if (fleet[j].kind == kind && fleet[j].id == part && n < 129)
                options[n++] = j;
        if (slot != v->slot)
            v->missing = 0;
        unsigned offer = live && n > 1 && !v->missing;
        unsigned open = atomic_load(&modal[i]), key = atomic_exchange(&keys[i], 0);
        unsigned sel = selection(i, kind, part), was = open;
        if (open && (!offer || v->kind != kind || v->part != part)) {
            choose(i, v->kind, v->part, v->committed);
            open = 0;
        } else if (offer) {
            if (!open && (key & 4)) {
                open = 1;
                v->committed = sel;
                v->cursor = 0;
                while (v->cursor + 1 < n && options[v->cursor] != sel)
                    v->cursor++;
            } else if (open) {
                if (key & 6) {
                    open = 0;
                    sel = v->committed;
                } else if (key & 1) {
                    open = 0;
                    v->committed = sel;
                    remember(&prefs.parts[i][kind][part], sel ? pack_key(fleet[sel].token) : 0);
                } else {
                    unsigned pos = v->cursor;
                    if (key & 0x11000)
                        pos = (pos + n - 1) % n;
                    else if (key & 0x44000)
                        pos = (pos + 1) % n;
                    else if (key & 0xaa300) {
                        unsigned pages = (n + 1) / 2;
                        pos = 2 * ((pos / 2 + ((key & 0x22100) ? pages - 1 : 1)) % pages) + (pos & 1);
                        if (pos >= n)
                            pos--;
                    }
                    v->cursor = pos;
                    sel = options[pos];
                }
                choose(i, kind, part, sel);
            }
        }
        atomic_store(&modal[i], open);
        atomic_store(&enabled[i], offer);
        unsigned marks = 0;
        for (unsigned j = 0; j < 3; j++)
            if (selection(i, j, panel_id(p, i, j)))
                marks |= 1u << j;
        unsigned flags = 1 + offer * 2 + open * 4 + marks * 8 + live * 64 + sel * 128;
        uint64_t l = slot - 0x30;
        int ok = 1;
        unsigned prev = v->phase;
        if (slot != v->slot || !offer)
            v->phase = 0;
        if (open && v->phase < 9)
            v->phase++;
        if (!open && v->phase)
            v->phase--;
        if (prev != v->phase || slot != v->slot) {
            ok = reveal_pane(c, l, "N_VSheet", v->phase / 9.f);
            if (!v->phase)
                v->flags = 0;
        }
        unsigned show = v->phase != 0;
        if (slot != v->slot || kind != v->kind || !offer) {
            if (*v->hint)
                variant_show(c, l, v->hint, 0);
            *v->hint = 0;
            v->reveal = 0;
        }
        if (offer) {
            if (!*v->hint)
                snprintf(v->hint, sizeof v->hint, "N_VHint%u%u", i, kind);
            unsigned last = v->reveal;
            if (show)
                v->reveal = last > 3 ? last - 3 : 0;
            else if (last < 9)
                v->reveal++;
            if (last != v->reveal)
                ok &= reveal_pane(c, l, v->hint, v->reveal / 9.f);
        }
        if (ok && v->flags == flags && slot == v->slot && v->kind == kind && v->part == part)
            continue;
        v->slot = slot;
        v->flags = flags;
        v->part = part;
        v->kind = kind;
        char name[24];
        if (*v->page)
            variant_show(c, l, v->page, 0);
        *v->page = 0;
        snprintf(name, sizeof name, "N_VPop%u", i);
        ok &= !!variant_show(c, l, name, show);
        if (show) {
            snprintf(v->page, sizeof v->page, "N_VPg%u_%u_%u", kind, part, v->cursor / 2);
            ok &= !!variant_show(c, l, v->page, 1);
        }
        for (unsigned j = 0; j < 3; j++) {
            snprintf(name, sizeof name, "N_VCur%u%u", i, j);
            variant_show(c, l, name, show && j == ((n % 2 && v->cursor == n - 1) ? 2 : (v->cursor & 1)));
            snprintf(name, sizeof name, "N_VMark%u", j);
            variant_show(c, l, name, !show && (marks & (1u << j)));
        }
        if (!ok) {
            if (open)
                choose(i, kind, part, v->committed);
            v->missing = 1;
            atomic_store(&enabled[i], 0);
            atomic_store(&modal[i], 0);
            continue;
        }
        if (offer && key && (was != open || (key & 0xff000))) {
            menu_sound(c, !was        ? 0x7000ee9367ull
                          : open      ? CURSOR_CUE
                          : (key & 6) ? 0x7000ed87cfull
                                      : 0x7000ed87bfull);
        }
        if (was != open) {
            Cpu saved = *c;
            f_70008bf2c8(c);
            if (c->x[0]) {
                c->x[1] = i;
                c->x[2] = !open;
                f_700049ae1c(c);
            }
            *c = saved;
        }
        if (offer) {
            Cpu saved = *c;
            c->x[0] = p;
            c->x[1] = i;
            c->x[2] = kind;
            f_70004c1fe0(c);
            *c = saved;
        }
    }
}

int variant_picture(uint64_t pane, unsigned *index) {
    for (int i = 0; i < 4; i++) {
        uint64_t w = win[i];
        if (!slots[i].focused || variant_window(w) < 0)
            continue;
        uint64_t layout = LD64(w + 0x1d0);
        if (!layout || !LD64(layout + 0x40))
            continue;
        uint64_t list = LD64(layout + 0xe8);
        if (!list || LD32(list) > 128 || !LD64(list + 8))
            continue;
        for (unsigned j = 0; j < LD32(list); j++) {
            uint64_t btn = LD64(LD64(list + 8) + 8 * j);
            if (btn && LD64(btn + 0x138) == pane && LD64(btn + 0xc0)) {
                uint64_t cell = LD64(LD64(btn + 0xc0) + 0x10);
                if (cell >= count_here(i))
                    return -1;
                if (index)
                    *index = (unsigned)cell;
                return i;
            }
        }
    }
    return -1;
}
// Pair with a body only if the native menu offers it.
unsigned paired_part(unsigned seat) {
    unsigned choice = variant_model(seat);
    unsigned pair = choice ? registry[choice - 1].paired : 0;
    return pair ? fleet[pair].id : ~0u;
}
void f_70004b43b4(Cpu *c);
static _Thread_local uint64_t name_panel;
static _Thread_local uint16_t *name_buffer;
int variant_name(uint64_t panel, const uint16_t *text) {
    if (!name_panel || name_panel != panel || !text || !*text)
        return 0;
    unsigned n = 0;
    while (n < 57 && text[n])
        n++;
    if (text[n])
        return 0;
    memcpy(name_buffer, text, (n + 1) * sizeof *text);
    return 1;
}
static void variant_tick(Cpu *c) {
    uint64_t p = c->x[0];
    if (!page || p != page)
        return;
    for (unsigned i = 0; i < 4; i++) {
        uint64_t w = win[i];
        if (!w)
            continue;
        uint64_t layout = LD64(w + 0x1d0);
        if (!layout || !LD64(layout + 0x40))
            continue;
        unsigned state = LD32(w + 0x120);
        int live = variant_window(w) >= 0;
        if (!live || state == 8) {
            if (slots[i].open) {
                variant_show(c, layout, registry[slots[i].open - 1].badges[LD32(p + 0x8c0) > 1], 0);
                grid_frame(c, layout, i, 0);
                atomic_store(&paging[i], 0);
                slots[i].open = 0;
                ST32(layout + 0x374, slots[i].before);
            }
            if (!live)
                continue;
        }
        unsigned sel = slots[i].committed;
        if (state >= 3 && state <= 7) {
            if (!slots[i].open) {
                slots[i].open = slots[i].focused;

                variant_show(c, layout, registry[slots[i].open - 1].badges[LD32(p + 0x8c0) > 1], 1);
            }
            if (!slots[i].wide && slots[i].total > 2) {
                grid_frame(c, layout, i, 1);
                if (slots[i].total > 6 && LD32(p + 0x8c0) > 1)
                    variant_show(c, layout, registry[slots[i].open - 1].badges[1], 0);
            }
            variant_show(c, layout, "N_ColorMario_00", 0);
            int paged = slots[i].total > 9 && state == 4;
            atomic_store(&paging[i], paged);
            unsigned key = atomic_exchange(&shoulders[i], 0);
            if (paged && key)
                turn_page(c, layout, i, key);
            if (slots[i].total > 9)
                page_controls(c, layout, i, 1, 0);
            if (state <= 4) {
                unsigned cell = LD32(layout + 0x168) + LD32(layout + 0x16c) * LD32(layout + 0xc8);
                unsigned n = count_here(i), index = grid_index(n, cell);
                if (index < n)
                    sel = slots[i].offset + index;
            }
        }
        uint64_t parts = LD64(p + 0x728);
        if (!parts || i >= LD32(parts + 0x1e8) || !LD64(parts + 0x1f0))
            continue;
        uint64_t panel = LD64(LD64(parts + 0x1f0) + 8 * i);
        if (!panel)
            continue;
        unsigned uid = option(i, sel);
        unsigned key = state * 512 + sel + 1;
        if (slots[i].label == key)
            continue;
        slots[i].label = key;
        Cpu saved = *c;
        c->sp -= 128;
        uint16_t *str = (uint16_t *)c->sp;
        if (uid)
            memcpy(str, registry[uid - 1].label, sizeof registry[0].label);
        else {
            // Use the same localized lookup as the native costume window.
            // Its fourth argument is a costume ID, not a row-major grid cell.
            str[0] = 0;
            name_panel = panel;
            name_buffer = str;
            c->x[0] = p;
            c->x[1] = i;
            c->x[2] = c->sp + 120;
            ST32(c->x[2], focus_id(i));
            c->x[3] = native_choice(i, sel, 0);
            c->x[30] = 0x70004b415cull;
            f_70004b43b4(c);
            name_panel = 0;
            name_buffer = NULL;
            *c = saved;
            if (!str[0])
                continue;
            c->sp -= 128;
        }
        if (slots[i].total > 9 && state <= 4) {
            char suffix[24];
            snprintf(suffix, sizeof suffix, "    %u/%u", slots[i].offset / 9 + 1, (slots[i].total + 8) / 9);
            size_t n = 0;
            while (n < 56 && str[n])
                n++;
            for (unsigned j = 0; suffix[j] && n < 63; j++)
                str[n++] = suffix[j];
            str[n] = 0;
        }
        c->x[0] = panel;
        c->x[1] = c->sp;
        c->x[30] = 0x70004b4cc0ull;
        f_70004be370(c);
        *c = saved;
    }
}

void bind_wave(Cpu *c) {
    const unsigned char *p = (const unsigned char *)c->x[21];
    if (!variants()->h.clips || (unsigned char)c->x[20] || !p || memcmp(p, "FWAV", 4))
        return;
    const struct Catalog *db = variants();
    unsigned size = LD32(c->x[21] + 12);
    for (unsigned k = 0; k < db->h.clips; k++) {
        const struct Clip *clip = &db->clips[k];
        if (size != clip->bytes || memcmp(p, db->waves + clip->base, size))
            continue;
        if (!variant_voice(clip->menu, clip->id)) {
            continue;
        }
        c->x[21] = (uintptr_t)(db->waves + clip->alt);
        return;
    }
}
