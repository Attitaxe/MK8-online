#pragma once

static inline bool race_heap(uint64_t address, uint64_t size, uint64_t end) {
    return !(address & 7) && address >= HEAP_BASE && address < end && size <= end - address;
}

extern int mk8_eight_players(void);

static inline uint64_t race_rules(uint64_t end) {
    uint64_t root = LD64(MAIN_BASE + 0x1358c70);
    if (root != MAIN_BASE + 0x133ebd0) return 0;
    uint64_t node = LD64(root + 0x20);
    if (!race_heap(node, 0x10, end)) return 0;
    uint64_t scene = LD64(node + 8);
    if (!race_heap(scene, 0x188, end) || LD32(scene + 0x184) != 4) return 0;
    uint64_t context = LD64(root + 0x28);
    if (!race_heap(context, 0x248, end)) return 0;
    uint64_t config = LD64(context + 0x240);
    if (!race_heap(config, 0x18, end)) return 0;
    uint64_t rules = LD64(config + 0x10);
    if (!race_heap(rules, 0x1a0, end)) return 0;
    return rules;
}

// MK8 4.0.1 main+0x86f154 counts local screens, excluding AI and remote drivers.
static inline uint32_t race_local_players(uint64_t rules) {
    return LD32(rules + (LD32(rules + 8) == 4 ? 0x19c : 0x188));
}
