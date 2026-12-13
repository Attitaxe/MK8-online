"""Program lookup memo (pre span, same pattern as pipe_memo).

The draw prologue builds ShaderKeys and hashes them per draw
(byte-at-a-time over code addresses + keys + rt kinds, plus a table walk),
even though consecutive draws usually repeat the same program and state.
A 64-entry direct-mapped memo (NvnProgram*, stage code addresses, vkey, fkey -> Prog*) skips the
hash and the walk on hits; misses fall through to the exact old path and
fill the slot. Cleared in vk_exec_reset alongside prog_tab (a reset leaks
Progs: a stale entry would dangle). Covers all get_program callers (draws,
mirror re-get, compute) since it lives inside the function. Anchors target
the post-shader_storage.py tree (dynamic prog_tab with mk8_prog_tab_slot).
"""

TAB_ANCHOR = "static uint32_t prog_tab_capacity, prog_tab_count;"

TAB_NEW = """static uint32_t prog_tab_capacity, prog_tab_count;
// MK8 (toolchain/prog_memo.py): direct-mapped memo of recent (program, keys).
// Draw-thread only (same assumption as the texture memo); cleared with
// prog_tab in vk_exec_reset (a reset leaks Progs: stale entries would dangle).
#define MK8_PGM_N 64
// The stage code addresses are part of the entry: nvnProgramSetShaders rewrites them on the
// same NvnProgram, and the table hash in get_program covers them too.
static struct { NvnProgram *np; uint64_t code[3]; bool gs; ShaderKey vk, fk; Prog *pr; } mk8_pgmem[MK8_PGM_N];
static inline bool mk8_pgmem_same(uint32_t s, const NvnProgram *np, bool gs) {
    if (mk8_pgmem[s].np != np || mk8_pgmem[s].gs != gs) return false;
    for (int i = 0; i < (gs ? 3 : 2); i++)
        if (mk8_pgmem[s].code[i] != np->stages[i].code_addr) return false;
    return true;
}
static inline void mk8_pgmem_fill(uint32_t s, NvnProgram *np, bool gs, const ShaderKey *vk, const ShaderKey *fk, Prog *pr) {
    mk8_pgmem[s].np = np;
    mk8_pgmem[s].gs = gs;
    for (int i = 0; i < 3; i++) mk8_pgmem[s].code[i] = i < (gs ? 3 : 2) ? np->stages[i].code_addr : 0;
    memcpy(&mk8_pgmem[s].vk, vk, sizeof *vk);
    memcpy(&mk8_pgmem[s].fk, fk, sizeof *fk);
    mk8_pgmem[s].pr = pr;
}"""

RESET_ANCHOR = "    prog_tab_count = 0;"

RESET_NEW = """    prog_tab_count = 0;
    memset(mk8_pgmem, 0, sizeof mk8_pgmem);  // MK8 (toolchain/prog_memo.py)"""

CHECK_OLD = """    bool gs = (np->stage_mask & 4) && np->stages[2].code_addr && g_vk.geometry;
    uint64_t h = 0xcbf29ce484222325ull;"""

CHECK_NEW = """    bool gs = (np->stage_mask & 4) && np->stages[2].code_addr && g_vk.geometry;
    uint32_t mslot = ((uint32_t)((uintptr_t)np >> 4)) & (MK8_PGM_N - 1);
    if (mk8_pgmem_same(mslot, np, gs) && !memcmp(&mk8_pgmem[mslot].vk, vkey, sizeof *vkey) &&
        !memcmp(&mk8_pgmem[mslot].fk, fkey, sizeof *fkey))
        return mk8_pgmem[mslot].pr;  // MK8 (toolchain/prog_memo.py): memo hit
    uint64_t h = 0xcbf29ce484222325ull;"""

HIT_OLD = "    if (prog_tab[slot].key) return prog_tab[slot].prog;"

HIT_NEW = """    if (prog_tab[slot].key) {
        mk8_pgmem_fill(mslot, np, gs, vkey, fkey, prog_tab[slot].prog);  // MK8 (toolchain/prog_memo.py): fill on hit
        return prog_tab[slot].prog;
    }"""

MISS_OLD = """    prog_tab_count++;
    prog_tab[slot].key = h;
    prog_tab[slot].prog = p;
    for (int i = 0; i < (gs ? 3 : 2); i++) {"""

MISS_NEW = """    prog_tab_count++;
    prog_tab[slot].key = h;
    prog_tab[slot].prog = p;
    mk8_pgmem_fill(mslot, np, gs, vkey, fkey, p);  // MK8 (toolchain/prog_memo.py): fill on miss
    for (int i = 0; i < (gs ? 3 : 2); i++) {"""


def replace(text, old, new, what):
    if text.count(old) != 1:
        raise ValueError("Program memo boundary changed: " + what)
    return text.replace(old, new, 1)


def prepare(runtime):
    from pathlib import Path

    path = Path(runtime) / "nvn/vulkan/exec.c"
    text = path.read_text(encoding="utf-8")
    if "toolchain/prog_memo.py" in text:
        return
    norm = text.replace("\r\n", "\n")
    norm = replace(norm, TAB_ANCHOR, TAB_NEW, "memo table")
    norm = replace(norm, RESET_ANCHOR, RESET_NEW, "reset")
    norm = replace(norm, CHECK_OLD, CHECK_NEW, "lookup")
    norm = replace(norm, HIT_OLD, HIT_NEW, "hit fill")
    norm = replace(norm, MISS_OLD, MISS_NEW, "miss fill")
    path.write_text(norm, encoding="utf-8")
