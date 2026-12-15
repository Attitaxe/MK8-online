"""Bounding-box fast reject for pending-write scans (pre span).

mk8_cw_pending() and gpu_read_pending() walk 64KB-page bitsets per call, and
under MK8_COMPUTE_SUBMIT=0 the mark sets saturate (marks clear only on flush,
and flushes almost never fire: PROF shows ~zero compute waits). Every draw
then pays full bit-walks for its 16 vertex streams + index, and every uniform
update pays one for its range — even when compute wrote nowhere near them.

Each mark set gains a bounding box (min/max marked page, union on mark,
reset on clear). Pending checks reject O(1) when the queried range lies
outside the box; overlapping ranges fall through to the exact old bit walk.
Invariant: the box always covers every set bit (mark extends, clear resets),
so a reject is always correct. No behavior change, only skipped work.
Must run after compute_flush (anchors on its generated code).
"""

CW_STATICS = """static uint64_t mk8_cw_bits[(HEAP_MAX >> GPU_READ_PAGE_SHIFT) / 64 + 1];
static bool mk8_cw_any;"""

CW_STATICS_NEW = """static uint64_t mk8_cw_bits[(HEAP_MAX >> GPU_READ_PAGE_SHIFT) / 64 + 1];
static bool mk8_cw_any;
static uint64_t mk8_cw_lo = ~0ull, mk8_cw_hi;  // MK8 (toolchain/pending_box.py): union of marked pages"""

CW_MARK = """    for (uint64_t pg = (addr - HEAP_BASE) >> GPU_READ_PAGE_SHIFT; pg <= (end - 1 - HEAP_BASE) >> GPU_READ_PAGE_SHIFT; pg++)
        mk8_cw_bits[pg >> 6] |= 1ull << (pg & 63);
    mk8_cw_any = true;"""

CW_MARK_NEW = """    uint64_t first = (addr - HEAP_BASE) >> GPU_READ_PAGE_SHIFT;
    uint64_t last = (end - 1 - HEAP_BASE) >> GPU_READ_PAGE_SHIFT;
    for (uint64_t pg = first; pg <= last; pg++)
        mk8_cw_bits[pg >> 6] |= 1ull << (pg & 63);
    if (first < mk8_cw_lo) mk8_cw_lo = first;  // MK8 (toolchain/pending_box.py)
    if (last > mk8_cw_hi) mk8_cw_hi = last;
    mk8_cw_any = true;"""

CW_PENDING = """static bool mk8_cw_pending(uint64_t addr, uint64_t size) {
    if (!mk8_cw_any || !size || addr < HEAP_BASE || addr >= HEAP_BASE + HEAP_MAX) return false;"""

CW_PENDING_NEW = """static bool mk8_cw_pending(uint64_t addr, uint64_t size) {
    if (!mk8_cw_any || !size || addr < HEAP_BASE || addr >= HEAP_BASE + HEAP_MAX) return false;
    uint64_t qlo = (addr - HEAP_BASE) >> GPU_READ_PAGE_SHIFT;  // MK8 (toolchain/pending_box.py): box reject
    uint64_t qhi = (addr + size > HEAP_BASE + HEAP_MAX ? HEAP_BASE + HEAP_MAX : addr + size);
    qhi = (qhi - 1 - HEAP_BASE) >> GPU_READ_PAGE_SHIFT;
    if (qhi < mk8_cw_lo || qlo > mk8_cw_hi) return false;"""

CW_CLEAR = """static void mk8_cw_clear(void) {
    if (mk8_cw_any) memset(mk8_cw_bits, 0, sizeof mk8_cw_bits);
    mk8_cw_any = false;
}"""

CW_CLEAR_NEW = """static void mk8_cw_clear(void) {
    if (mk8_cw_any) memset(mk8_cw_bits, 0, sizeof mk8_cw_bits);
    mk8_cw_any = false;
    mk8_cw_lo = ~0ull; mk8_cw_hi = 0;  // MK8 (toolchain/pending_box.py)
}"""

GR_MARK = """static void gpu_read_mark(uint64_t addr, uint64_t size) {
    if (!size || addr < HEAP_BASE || addr >= HEAP_BASE + HEAP_MAX) return;
    uint64_t end = addr + size > HEAP_BASE + HEAP_MAX ? HEAP_BASE + HEAP_MAX : addr + size;
    for (uint64_t pg = (addr - HEAP_BASE) >> GPU_READ_PAGE_SHIFT; pg <= (end - 1 - HEAP_BASE) >> GPU_READ_PAGE_SHIFT; pg++)
        gpu_read_bits[pg >> 6] |= 1ull << (pg & 63);
    gpu_read_any = true;
}"""

GR_MARK_NEW = """static uint64_t gpu_read_lo = ~0ull, gpu_read_hi;  // MK8 (toolchain/pending_box.py): union of marked pages
static void gpu_read_mark(uint64_t addr, uint64_t size) {
    if (!size || addr < HEAP_BASE || addr >= HEAP_BASE + HEAP_MAX) return;
    uint64_t end = addr + size > HEAP_BASE + HEAP_MAX ? HEAP_BASE + HEAP_MAX : addr + size;
    uint64_t first = (addr - HEAP_BASE) >> GPU_READ_PAGE_SHIFT;
    uint64_t last = (end - 1 - HEAP_BASE) >> GPU_READ_PAGE_SHIFT;
    for (uint64_t pg = first; pg <= last; pg++)
        gpu_read_bits[pg >> 6] |= 1ull << (pg & 63);
    if (first < gpu_read_lo) gpu_read_lo = first;
    if (last > gpu_read_hi) gpu_read_hi = last;
    gpu_read_any = true;
}"""

GR_PENDING = """static bool gpu_read_pending(uint64_t addr, uint64_t size) {
    if (!gpu_read_any || !size || addr < HEAP_BASE || addr >= HEAP_BASE + HEAP_MAX) return false;"""

GR_PENDING_NEW = """static bool gpu_read_pending(uint64_t addr, uint64_t size) {
    if (!gpu_read_any || !size || addr < HEAP_BASE || addr >= HEAP_BASE + HEAP_MAX) return false;
    uint64_t qlo = (addr - HEAP_BASE) >> GPU_READ_PAGE_SHIFT;  // MK8 (toolchain/pending_box.py): box reject
    uint64_t qhi = (addr + size > HEAP_BASE + HEAP_MAX ? HEAP_BASE + HEAP_MAX : addr + size);
    qhi = (qhi - 1 - HEAP_BASE) >> GPU_READ_PAGE_SHIFT;
    if (qhi < gpu_read_lo || qlo > gpu_read_hi) return false;"""

GR_CLEAR = """    mk8_cw_clear();
    if (gpu_read_any) memset(gpu_read_bits, 0, sizeof gpu_read_bits);"""

GR_CLEAR_NEW = """    mk8_cw_clear();
    gpu_read_lo = ~0ull; gpu_read_hi = 0;  // MK8 (toolchain/pending_box.py)
    if (gpu_read_any) memset(gpu_read_bits, 0, sizeof gpu_read_bits);"""


def replace(text, old, new, what):
    if text.count(old) != 1:
        raise ValueError("Pending box boundary changed: " + what)
    return text.replace(old, new, 1)


def prepare(runtime):
    from pathlib import Path

    path = Path(runtime) / "nvn/vulkan/exec.c"
    text = path.read_text(encoding="utf-8")
    if "toolchain/pending_box.py" in text:
        return
    norm = text.replace("\r\n", "\n")
    norm = replace(norm, CW_STATICS, CW_STATICS_NEW, "cw statics")
    norm = replace(norm, CW_MARK, CW_MARK_NEW, "cw mark")
    norm = replace(norm, CW_PENDING, CW_PENDING_NEW, "cw pending")
    norm = replace(norm, CW_CLEAR, CW_CLEAR_NEW, "cw clear")
    norm = replace(norm, GR_MARK, GR_MARK_NEW, "gpu_read mark")
    norm = replace(norm, GR_PENDING, GR_PENDING_NEW, "gpu_read pending")
    norm = replace(norm, GR_CLEAR, GR_CLEAR_NEW, "gpu_read clear")
    path.write_text(norm, encoding="utf-8")
