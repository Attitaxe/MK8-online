"""Serve vertex/index data from the device-local vertex cache when the guest heap is not imported (runtime only).

Integrated GPUs with little shared memory do not import the guest heap (toolchain/shared_vram.py), and then
guest_direct refused every range: each draw copied its vertex streams and index data into the upload ring, scanning
the indices for the copy size. On an Intel UHD 620 laptop a Mario Kart Stadium race uploaded 1.3-1.8 GB every 2 s and
the render thread spent ~280 ms of every 2 s on those copies, while the course geometry barely changes.

The vertex cache already keeps a device-local buffer per bound range and refreshes only the pages the CPU wrote
(OS page write tracking, asked at submission in vc_flush); it required the import only because its refresh copies
from the imported heap. Without the import, vc_flush now copies each run of written pages from guest memory through
the upload ring and then into the cache entry, in the same upload command buffer that completes before the draws.

Everything that protected the cache with the import still applies: guest_direct marks the pages as read by the GPU
(an in-stream CPU update to them flushes first), pages a storing shader may write are never cached, and the compute
results kept on the GPU (toolchain/compute_gpu.py) are checked before guest_direct. MK8_VCACHE_STAGED=0 keeps the
per-draw copies; LARECOMP_VK_VCACHE=0 turns the whole cache off as before.
"""
from pathlib import Path

GUEST_OLD = '        if (!gmem_buf || addr + size > HEAP_BASE + HEAP_MAX) return false;\n'
GUEST_NEW = ('        if ((!gmem_buf && !mk8_vc_staged()) || addr + size > HEAP_BASE + HEAP_MAX) return false;'
             '  // MK8 (toolchain/vcache_staged.py)\n')

LOOKUP_OLD = '    if (!vc_on || !gmem_buf || size > VC_MAX_RANGE) return false;\n'
LOOKUP_NEW = ('    if (!vc_on || (!gmem_buf && !mk8_vc_staged()) || size > VC_MAX_RANGE) return false;'
              '  // MK8 (toolchain/vcache_staged.py)\n')

FLUSH_OLD = '''        if (nc) {
            VkBuffer src = gmem_buf;
'''
FLUSH_NEW = '''        if (nc && !gmem_buf) {  // MK8 (toolchain/vcache_staged.py): no import - the written pages from guest memory
            for (int k = 0; k < nc; k++) {
                VkSpan sp = vk_transient_copy((const void *)(uintptr_t)(HEAP_BASE + cp[k].srcOffset), cp[k].size, 256);
                VkBufferCopy one = {sp.off, cp[k].dstOffset, cp[k].size};
                vkCmdCopyBuffer(cb, sp.buf, e->buf, 1, &one);
                prof_vc_copied += cp[k].size;
                mk8_vc_staged_bytes += cp[k].size;
            }
            nc = 0;
        }
        if (nc) {
            VkBuffer src = gmem_buf;
'''

DECL_ANCHOR = 'static bool vcache_lookup(uint64_t addr, uint64_t size, VkBuffer *buf, VkDeviceSize *off) {\n'
DECL = '''// MK8 (toolchain/vcache_staged.py): the vertex cache without the heap import (MK8_VCACHE_STAGED=0: per-draw copies)
static uint64_t mk8_vc_staged_bytes;
static bool mk8_vc_staged(void) {
    static int on = -1;
    if (on < 0) {
        const char *e = getenv("MK8_VCACHE_STAGED");
        on = !e || e[0] != '0';
        LOG("[mk8] vertex cache without the heap import: %s\\n", on ? "on" : "off (MK8_VCACHE_STAGED=0)");
    }
    return on;
}
'''

# The periodic stats line reports the cache's bytes, so a run shows what it keeps and refreshes.
STATS_OLD = '    stat_draws = stat_skipped = stat_passes = stat_dispatches = stat_flushes = stat_wait_ns = 0;\n    return stats_text;\n'
STATS_NEW = '''    if (!gmem_buf && mk8_vc_staged_bytes) {  // MK8 (toolchain/vcache_staged.py)
        size_t n = strlen(stats_text);
        snprintf(stats_text + n, sizeof stats_text - n, " | vcache %.0f MB kept, %.1f MB refreshed", vc_bytes / 1048576.0,
                 mk8_vc_staged_bytes / 1048576.0);
        mk8_vc_staged_bytes = 0;
    }
    stat_draws = stat_skipped = stat_passes = stat_dispatches = stat_flushes = stat_wait_ns = 0;
    return stats_text;
'''
STATS_DECL_ANCHOR = 'static char stats_text[2048];\n'
STATS_DECL = STATS_DECL_ANCHOR + ('static uint64_t mk8_vc_staged_bytes, vc_bytes;  // MK8 (toolchain/vcache_staged.py): '
                                  'stats (defined with the vertex cache)\n'
                                  'static VkBuffer gmem_buf;  // MK8 (toolchain/vcache_staged.py): (defined with the import)\n')


def prepare(runtime: Path):
    ex = runtime/'nvn/vulkan/exec.c'
    text = ex.read_text(encoding='utf-8')
    if 'toolchain/vcache_staged.py' in text:
        return
    for old, what in ((GUEST_OLD, 'guest_direct'), (LOOKUP_OLD, 'vcache_lookup'), (FLUSH_OLD, 'vc_flush'),
                      (DECL_ANCHOR, 'vcache_lookup declaration'), (STATS_OLD, 'stats tail'),
                      (STATS_DECL_ANCHOR, 'stats text')):
        if text.count(old) != 1:
            raise ValueError('vcache staged boundary changed: ' + what)
    text = text.replace(GUEST_OLD, GUEST_NEW, 1)
    text = text.replace(LOOKUP_OLD, LOOKUP_NEW, 1)
    text = text.replace(FLUSH_OLD, FLUSH_NEW, 1)
    text = text.replace(DECL_ANCHOR, DECL + DECL_ANCHOR, 1)
    text = text.replace(STATS_OLD, STATS_NEW, 1)
    text = text.replace(STATS_DECL_ANCHOR, STATS_DECL, 1)
    ex.write_text(text, encoding='utf-8')
