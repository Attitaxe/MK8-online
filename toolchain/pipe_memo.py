"""Pipeline memo + active-attribute iteration (MT-0904a, key span).

PROF baseline 08/12/2026: the draw-path `key` span costs ~0.75 ms/frame
(~83 ms per ~110-frame window): pipe_key build (memset 700B + 32-attr scan +
16-stream scan) + FNV hash over 700B + pipe table walk, per draw. Same-material
draws repeat the full key (UBO contents are not in the key), so:
- 64-entry direct-mapped memo (Prog*, key -> hash, Pipe*): hits skip the hash
  and the table walk. Misses fall through to the exact old path and fill the
  slot. Cleared in vk_exec_reset alongside pipe_tab (a reset leaks Pipes, so a
  stale memo entry would dangle).
- Attribute loop iterates only set bits of attr_mask (order-independent array
  fills) instead of scanning all 32 lanes per draw.
Anchors target the post-shader_storage.py tree (dynamic pipe_tab with
mk8_pipe_tab_slot), after pipeline_key_cache.py (whose pipe_key_cached
supplies ph; runs first in host.py). Draw-thread only, same assumption as the existing texture
memo. Semantics identical: the same Pipe* (ready or pending-handled below)
or the table path.
"""

TAB_ANCHOR = "static uint32_t pipe_tab_capacity, pipe_tab_count;"

TAB_NEW = """static uint32_t pipe_tab_capacity, pipe_tab_count;
// MK8 (toolchain/pipe_memo.py): direct-mapped memo of recent (Prog, PipeKey).
// Draw-thread only (same assumption as the texture memo); cleared with
// pipe_tab in vk_exec_reset (a reset leaks Pipes: stale entries would dangle).
#define MK8_PMEM_N 64
static struct { Prog *pr; uint64_t hash; Pipe *pp; PipeKey k; } mk8_pmem[MK8_PMEM_N];"""

RESET_ANCHOR = "    pipe_tab_count = 0;"

RESET_NEW = """    pipe_tab_count = 0;
    memset(mk8_pmem, 0, sizeof mk8_pmem);  // MK8 (toolchain/pipe_memo.py)"""

LOOKUP_OLD = """k.color[0], k.color[1], k.a2c);
    uint32_t pslot = mk8_pipe_tab_slot(ph);
    Pipe *pp = pipe_tab[pslot].pipe;
    if (!pp) {"""

LOOKUP_NEW = """k.color[0], k.color[1], k.a2c);
    Pipe *pp;  // MK8 (toolchain/pipe_memo.py): ph comes from pipe_key_cached (pipeline_key_cache.py runs first)
    uint32_t mslot = ((uint32_t)((uintptr_t)pr >> 4)) & (MK8_PMEM_N - 1);
    uint32_t pslot = 0;  // (table slot; only meaningful on a memo miss)
    if (mk8_pmem[mslot].pr == pr && !memcmp(&mk8_pmem[mslot].k, &k, sizeof k)) {
        pp = mk8_pmem[mslot].pp;  // MK8 (toolchain/pipe_memo.py): memo hit
    } else {
        pslot = mk8_pipe_tab_slot(ph);
        pp = pipe_tab[pslot].pipe;
    }
    if (!pp) {"""

STORE_OLD = """        pipe_tab_count++;
    pipe_tab[pslot].key = ph;
        pipe_tab[pslot].pipe = pp;
    }
    if (shader_mode() == SHADERS_PREFETCH && atomic_load(&pp->state) == BUILD_PENDING) {"""

STORE_NEW = """        pipe_tab_count++;
    pipe_tab[pslot].key = ph;
        pipe_tab[pslot].pipe = pp;
        mk8_pmem[mslot].pr = pr;  // MK8 (toolchain/pipe_memo.py): fill on miss
        mk8_pmem[mslot].hash = ph;
        mk8_pmem[mslot].pp = pp;
        memcpy(&mk8_pmem[mslot].k, &k, sizeof k);
    }
    if (shader_mode() == SHADERS_PREFETCH && atomic_load(&pp->state) == BUILD_PENDING) {"""

ATTR_OLD = """    for (int i = 0; i < 32; i++) {
        if (!(pr->vi->attr_mask & (1u << i))) continue;
        k->attr_mask |= 1u << i;"""

ATTR_NEW = """    for (uint32_t am = pr->vi->attr_mask; am;) {  // MK8 (toolchain/pipe_memo.py): active lanes only
        int i = __builtin_ctz(am);
        am &= am - 1;
        k->attr_mask |= 1u << i;"""


def replace(text, old, new, what):
    if text.count(old) != 1:
        raise ValueError("Pipe memo boundary changed: " + what)
    return text.replace(old, new, 1)


def prepare(runtime):
    from pathlib import Path

    path = Path(runtime) / "nvn/vulkan/exec.c"
    text = path.read_text(encoding="utf-8")
    if "toolchain/pipe_memo.py" in text:
        return
    norm = text.replace("\r\n", "\n")
    norm = replace(norm, TAB_ANCHOR, TAB_NEW, "memo table")
    norm = replace(norm, RESET_ANCHOR, RESET_NEW, "reset")
    norm = replace(norm, LOOKUP_OLD, LOOKUP_NEW, "lookup")
    norm = replace(norm, STORE_OLD, STORE_NEW, "store")
    norm = replace(norm, ATTR_OLD, ATTR_NEW, "attr loop")
    path.write_text(norm, encoding="utf-8")
