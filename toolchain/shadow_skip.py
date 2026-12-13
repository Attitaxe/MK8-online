"""Skip the shadow-array scan for programs without shadow samplers (misc span).

The per-draw shadow-array scan walks up to 64 texture slots with table/cache
lookups per slot (~0.45 ms/frame in PROF as part of `misc`). But its first two
filters (slot.shadow, TEXTYPE_2D_ARRAY) are static per program: if no slot can
match, the whole scan is dead work. Compute that once per Prog (same lazy
pattern as descriptor_scan's binding lists) and skip the loop entirely.
Semantics identical: a program without shadow-array slots never produced a
`prepared_arrays` bit, so skipping leaves every downstream read unchanged.
Must run after shadow_fallback (the loop) and predraw_profile (the tail anchor).
"""

PROG_ANCHOR = """    VkBindingInfo binds[MAX_BIND];
    int nbinds;"""

PROG_NEW = """    VkBindingInfo binds[MAX_BIND];
    int nbinds;
    // MK8 (toolchain/shadow_skip.py): static per program; skip the 64-slot shadow scan when none can match.
    bool shadow_arrays_known, has_shadow_arrays;"""

SCAN_OLD = """    VkDescriptorImageInfo fii[64];
    uint64_t prepared_arrays = 0;
    for (int i = 0; i < pr->fi->ntex && i < 64; ++i) {"""

SCAN_NEW = """    VkDescriptorImageInfo fii[64];
    uint64_t prepared_arrays = 0;
    if (!pr->shadow_arrays_known) {  // MK8 (toolchain/shadow_skip.py)
        pr->has_shadow_arrays = false;
        for (int i = 0; i < pr->fi->ntex && i < 64; ++i)
            if (pr->fi->tex[i].shadow && pr->fi->tex[i].type == TEXTYPE_2D_ARRAY) { pr->has_shadow_arrays = true; break; }
        pr->shadow_arrays_known = true;
    }
    if (pr->has_shadow_arrays) {
    for (int i = 0; i < pr->fi->ntex && i < 64; ++i) {"""

TAIL_OLD = """    }
    uint64_t prof_tmi_ = prof ? SDL_GetTicksNS() : 0;  // MK8 (toolchain/predraw_profile.py)"""

TAIL_NEW = """    }
    }  // MK8 (toolchain/shadow_skip.py)
    uint64_t prof_tmi_ = prof ? SDL_GetTicksNS() : 0;  // MK8 (toolchain/predraw_profile.py)"""


def replace(text, old, new, what):
    if text.count(old) != 1:
        raise ValueError("Shadow skip boundary changed: " + what)
    return text.replace(old, new, 1)


def prepare(runtime):
    from pathlib import Path

    path = Path(runtime) / "nvn/vulkan/exec.c"
    text = path.read_text(encoding="utf-8")
    if "toolchain/shadow_skip.py" in text:
        return
    norm = text.replace("\r\n", "\n")
    norm = replace(norm, PROG_ANCHOR, PROG_NEW, "Prog fields")
    norm = replace(norm, SCAN_OLD, SCAN_NEW, "scan guard")
    norm = replace(norm, TAIL_OLD, TAIL_NEW, "scan close")
    path.write_text(norm, encoding="utf-8")
