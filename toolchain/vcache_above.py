"""Serve vertex/index data above the capped heap import from the device-local vertex cache.

At a cap below the data (e.g. 512 MB) guest_direct fell back to a transient copy per draw, which turned course loads
into 0.5-1.1 s bursts. The existing vcache already keeps a device-local buffer per range and refreshes only CPU-written
pages; it only refused ranges past gmem_size because vc_flush copies from the imported heap. Above the cap, copy from
guest memory through the upload ring instead: one sequential copy per range at first use, reused by every later draw.
MK8_GMEM_MB=0 keeps the previous behaviour for the ranges the import covers.
"""
from pathlib import Path

GUEST_OLD = '''static bool guest_direct(uint64_t addr, uint64_t size, VkBuffer *buf, VkDeviceSize *off) {
    static int copy = -1;
    if (copy < 0) copy = getenv("LARECOMP_VK_COPY_VERTICES") != NULL;
    if (copy || addr < HEAP_BASE) return false;
    if (addr + size > HEAP_BASE + gmem_size && kernel_heap_size() != gmem_tried) { gmem_tried = kernel_heap_size(); gmem_info(); }
    if (!gmem_buf || addr + size > HEAP_BASE + gmem_size) {
        static uint64_t hi;  // MK8 (toolchain/gmem_cap.py): how far past the import vertex/index data goes
        if (gmem_buf && addr + size - HEAP_BASE > hi) {
            hi = addr + size - HEAP_BASE;
            LOG("[gmem] vertex/index above the import: end offset %llu MB (import %llu MB)\\n",
                (unsigned long long)(hi >> 20), (unsigned long long)(gmem_size >> 20));
        }
        return false;
    }
    if (addr - HEAP_BASE + size > gmem_direct_limit()) return false;
    gpu_read_mark(addr, size);  // (read when the submission runs: see gpu_read_mark)
    if (vcache_lookup(addr, size, buf, off)) return true;
    *buf = gmem_buf;
    *off = addr - HEAP_BASE;
    return true;
}
'''

GUEST_NEW = '''static bool guest_direct(uint64_t addr, uint64_t size, VkBuffer *buf, VkDeviceSize *off) {
    static int copy = -1;
    if (copy < 0) copy = getenv("LARECOMP_VK_COPY_VERTICES") != NULL;
    if (copy || addr < HEAP_BASE) return false;
    if (addr + size > HEAP_BASE + gmem_size && kernel_heap_size() != gmem_tried) { gmem_tried = kernel_heap_size(); gmem_info(); }
    bool above = !gmem_buf || addr + size > HEAP_BASE + gmem_size;  // MK8 (toolchain/vcache_above.py)
    if (above) {
        if (!gmem_buf || addr + size > HEAP_BASE + HEAP_MAX) return false;
    } else if (addr - HEAP_BASE + size > gmem_direct_limit()) {
        return false;
    }
    gpu_read_mark(addr, size);  // (read when the submission runs: see gpu_read_mark)
    if (vcache_lookup(addr, size, buf, off)) return true;  // (now also above the import: vc_flush copies from guest memory)
    if (above) {
        static uint64_t hi;  // MK8 (toolchain/gmem_cap.py): how far past the import vertex/index data goes
        if (addr + size - HEAP_BASE > hi) {
            hi = addr + size - HEAP_BASE;
            LOG("[gmem] vertex/index above the import and the cache: end offset %llu MB (import %llu MB)\\n",
                (unsigned long long)(hi >> 20), (unsigned long long)(gmem_size >> 20));
        }
        return false;
    }
    *buf = gmem_buf;
    *off = addr - HEAP_BASE;
    return true;
}
'''

LOOKUP_OLD = '    if (hi > gmem_size) return false;\n'
LOOKUP_NEW = '    if (hi > HEAP_MAX) return false;  // MK8 (toolchain/vcache_above.py): the cache serves above the import\n'

FLUSH_OLD = '''        if (nc) {
            vkCmdCopyBuffer(cb, gmem_buf, e->buf, (uint32_t)nc, cp);
            for (int k = 0; k < nc; k++) prof_vc_copied += cp[k].size;
        }
'''
FLUSH_NEW = '''        if (nc) {
            VkBuffer src = gmem_buf;
            VkDeviceSize adj = 0;
            if (gmem_size && e->hi > gmem_size) {  // MK8 (toolchain/vcache_above.py): above the import, from guest memory
                VkSpan sp = vk_transient_copy((const void *)(uintptr_t)(HEAP_BASE + e->lo), e->hi - e->lo, 256);
                src = sp.buf;
                adj = sp.off - e->lo;
            }
            for (int k = 0; k < nc; k++) cp[k].srcOffset += adj;
            vkCmdCopyBuffer(cb, src, e->buf, (uint32_t)nc, cp);
            for (int k = 0; k < nc; k++) prof_vc_copied += cp[k].size;
        }
'''


STAGE_DECL = """
// MK8 (toolchain/vcache_above.py): second host-pointer import covering the heap above the
// capped main import, used purely as a vkCmdCopyBuffer source (no fetches, no shader reads).
static void mk8_stage_reset(void);
static bool mk8_stage_ensure(void);
static VkBuffer mk8_stage_buf = VK_NULL_HANDLE;
static VkDeviceMemory mk8_stage_mem = VK_NULL_HANDLE;
static uint64_t mk8_stage_for;
static bool mk8_stage_ensure(void) {
    if (mk8_stage_buf && mk8_stage_for != gmem_size) mk8_stage_reset();  // (heap regrew: rebuild below)
    if (mk8_stage_buf) return true;
    if (!gmem_buf || !gmem_size) return false;
    uint64_t base = HEAP_BASE + gmem_size, size = HEAP_MAX - gmem_size;
    PFN_vkGetMemoryHostPointerPropertiesEXT props =
        (PFN_vkGetMemoryHostPointerPropertiesEXT)vkGetDeviceProcAddr(g_vk.dev, "vkGetMemoryHostPointerPropertiesEXT");
    VkMemoryHostPointerPropertiesEXT mp = {.sType = VK_STRUCTURE_TYPE_MEMORY_HOST_POINTER_PROPERTIES_EXT};
    if (!props || props(g_vk.dev, VK_EXTERNAL_MEMORY_HANDLE_TYPE_HOST_ALLOCATION_BIT_EXT, (void *)(uintptr_t)base, &mp) != VK_SUCCESS ||
        !mp.memoryTypeBits)
        return false;
    VkImportMemoryHostPointerInfoEXT imp = {.sType = VK_STRUCTURE_TYPE_IMPORT_MEMORY_HOST_POINTER_INFO_EXT,
                                            .handleType = VK_EXTERNAL_MEMORY_HANDLE_TYPE_HOST_ALLOCATION_BIT_EXT,
                                            .pHostPointer = (void *)(uintptr_t)base};
    VkMemoryAllocateInfo ai = {.sType = VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO, .pNext = &imp,
                               .allocationSize = size, .memoryTypeIndex = (uint32_t)__builtin_ctz(mp.memoryTypeBits)};
    VkDeviceMemory mem;
    if (vkAllocateMemory(g_vk.dev, &ai, NULL, &mem) != VK_SUCCESS) return false;
    VkExternalMemoryBufferCreateInfo eb = {.sType = VK_STRUCTURE_TYPE_EXTERNAL_MEMORY_BUFFER_CREATE_INFO,
                                           .handleTypes = VK_EXTERNAL_MEMORY_HANDLE_TYPE_HOST_ALLOCATION_BIT_EXT};
    VkBufferCreateInfo bi = {.sType = VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO, .pNext = &eb, .size = size,
                             .usage = VK_BUFFER_USAGE_TRANSFER_SRC_BIT};
    VkBuffer buf;
    if (vkCreateBuffer(g_vk.dev, &bi, NULL, &buf) != VK_SUCCESS) { vkFreeMemory(g_vk.dev, mem, NULL); return false; }
    vkBindBufferMemory(g_vk.dev, buf, mem, 0);
    mk8_stage_buf = buf;
    mk8_stage_mem = mem;
    mk8_stage_for = gmem_size;
    LOG("[vk] guest heap staging import: %llu MB above the %llu MB import\\n",
        (unsigned long long)(size >> 20), (unsigned long long)(gmem_size >> 20));
    return true;
}
static void mk8_stage_reset(void) {
    if (!mk8_stage_buf) return;
    vk_wait_seq(submit_seq);  // (may still be a copy source in flight)
    vkDestroyBuffer(g_vk.dev, mk8_stage_buf, NULL);
    vkFreeMemory(g_vk.dev, mk8_stage_mem, NULL);
    mk8_stage_buf = VK_NULL_HANDLE;
    mk8_stage_mem = VK_NULL_HANDLE;
    mk8_stage_for = 0;
}
static VkSpan mk8_stage_span(uint64_t lo, uint64_t hi) {
    if (mk8_stage_ensure() && lo >= HEAP_BASE + mk8_stage_for && hi <= HEAP_BASE + HEAP_MAX)
        return (VkSpan){mk8_stage_buf, lo - (HEAP_BASE + mk8_stage_for), NULL};
    return vk_transient_copy((const void *)(uintptr_t)(HEAP_BASE + lo), hi - lo, 256);
}
"""


STAGE_ANCHOR = 'void vc_flush(void) {'


STAGE_BRANCH_OLD = """            if (gmem_size && e->hi > gmem_size) {  // MK8 (toolchain/vcache_above.py): above the import, from guest memory
                VkSpan sp = vk_transient_copy((const void *)(uintptr_t)(HEAP_BASE + e->lo), e->hi - e->lo, 256);
                src = sp.buf;
                adj = sp.off - e->lo;
            }"""


STAGE_BRANCH_NEW = """            if (gmem_size && e->hi > gmem_size) {  // MK8 (toolchain/vcache_above.py): above the import, from the staging import
                VkSpan sp = mk8_stage_span(e->lo, e->hi);
                src = sp.buf;
                adj = sp.off - e->lo;
            }"""


STAGE_RESET_OLD = """    gmem_size = gmem_tried = 0;
"""


STAGE_RESET_NEW = """    gmem_size = gmem_tried = 0;
    mk8_stage_reset();
"""


def replace_branch(text):
    if text.count(STAGE_BRANCH_OLD) != 1:
        raise ValueError('vcache stage boundary changed: above-cap branch')
    text = text.replace(STAGE_BRANCH_OLD, STAGE_BRANCH_NEW, 1)
    if text.count(STAGE_RESET_OLD) != 1:
        raise ValueError('vcache stage boundary changed: reset')
    return text.replace(STAGE_RESET_OLD, STAGE_RESET_NEW, 1)


def prepare(runtime: Path):
    ex = runtime/'nvn/vulkan/exec.c'
    text = ex.read_text(encoding='utf-8')
    if 'toolchain/vcache_above.py' in text:
        return
    for old, new in ((GUEST_OLD, GUEST_NEW), (LOOKUP_OLD, LOOKUP_NEW), (FLUSH_OLD, FLUSH_NEW)):
        if text.count(old) != 1:
            raise ValueError('vcache above boundary changed: ' + old.strip()[:50])
        text = text.replace(old, new, 1)
    if text.count(STAGE_ANCHOR) != 1:
        raise ValueError('vcache stage boundary changed: vc_flush')
    text = text.replace(STAGE_ANCHOR, STAGE_DECL + STAGE_ANCHOR, 1)
    text = replace_branch(text)
    ex.write_text(text, encoding='utf-8')
