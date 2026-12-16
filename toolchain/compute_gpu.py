"""Keep compute results on the GPU when the guest heap is not imported, and let later draws bind them.

Integrated GPUs with little shared memory do not import the guest heap (toolchain/shared_vram.py). Their compute
dispatches then had no way to reach guest memory: gfast_prepare returned before filling the address table, so loads
and stores went to the 4 KB zero buffer gmem_info() binds without the import, and the results were dropped. Every
draw whose vertex or index range shared a 64 KB page with a dispatch's storage buffers still waited for that dispatch
on the CPU (toolchain/compute_flush.py: mk8_cw_before_draw). On an Intel UHD 620 that was about one wait per
dispatch, ~60,000 a race and 550-660 ms of waiting every 2 s.

Here such a dispatch gets the same address table as gfast_prepare, over a copy of its storage buffers in transient
memory: guest memory copied on the CPU, then the parts that earlier dispatches still own copied on the GPU, so chains
of dispatches see each other's results. After a storing dispatch each range becomes a live result: guest range, the
buffer and offset holding it, and the submission that writes it.

- A vertex stream or index range inside the newest live result that overlaps it binds that buffer directly. The
  newest one holds the whole range because it was filled from the older ones.
- A read that overlaps no live result needs no wait (byte ranges instead of 64 KB pages).
- A read that only partly overlaps one waits as before; the wait writes the results back first.
- Once its submission is done, a result is copied back to guest memory (the CPU write-back): after every GPU wait
  (vk_wait_seq, which SyncWait, flushes and report values use), after each submit, and before the transient ring
  reuses a chunk. A bound result holds its chunk until the draws that read it are done.
- At a submit with no live result and no untracked write, the 64 KB page marks are cleared too (they used to go
  only with the waits), and a CPU copy counts as unguarded only when it overlaps a live result.

The write-back copies whole storage buffers, as gfast_finish does with the import: like there, the game must not
write a buffer on the CPU while a dispatch on it is still in flight. Draw-stage storage buffers are still copied per
draw from guest memory (gfx_gmap) and see a live result only once it is written back (counted in the log line).

Dispatches whose buffers do not fit (outside the heap, over 8 MB, more than GMAP_MAX ranges) keep the old path and
make every read wait until the next flush. MK8_CW_GPU=0 restores the old path. With the heap imported nothing changes.
"""

FORWARD_ANCHOR = 'static void cq_resolve_done(uint64_t done);\n'
FORWARD = '''// MK8 (toolchain/compute_gpu.py): compute results kept on the GPU without the heap import
static void mk8_cwg_retire(uint64_t done);
static int mk8_cwg_n;        // live results
static bool mk8_cwg_unsafe;  // a storing dispatch since the last flush has results nobody tracks: every read waits
static bool mk8_cwg_used;
static int mk8_cwg_find(uint64_t a, uint64_t n);
static void mk8_cw_clear(void);
'''

WAIT_OLD = '    else if (r == VK_SUCCESS) cq_resolve_done(seq);'
WAIT_NEW = ('    else if (r == VK_SUCCESS) { cq_resolve_done(seq); mk8_cwg_retire(seq); }  '
            '// (compute_gpu.py: results written back before the caller reads)')

SUBMIT_OLD = '    ring_retire();\n    vk_collect_dead();\n}\n'
SUBMIT_NEW = ('    ring_retire();\n    vk_collect_dead();\n'
              '    if (__atomic_load_n(&mk8_cwg_n, __ATOMIC_ACQUIRE)) mk8_cwg_retire(vk_completed_seq());  // (compute_gpu.py)\n'
              '    // (no live result and nothing untracked: no compute write is pending, so the page marks go too)\n'
              '    if (mk8_cwg_used && !mk8_cwg_unsafe && !__atomic_load_n(&mk8_cwg_n, __ATOMIC_ACQUIRE)) mk8_cw_clear();\n'
              '}\n')

RING_OLD = '    uint64_t done = vk_completed_seq();\n    int pick = -1;\n'
RING_NEW = ('    uint64_t done = vk_completed_seq();\n'
            '    mk8_cwg_retire(done);  // (compute_gpu.py: results in a chunk go back to guest memory before it is reused)\n'
            '    int pick = -1;\n')

CLEAR_OLD = 'static void mk8_cw_clear(void) {\n'
CLEAR_NEW = CLEAR_OLD + '    mk8_cwg_unsafe = false;  // (compute_gpu.py: after a flush every result is back in guest memory)\n'

IMPL_ANCHOR = 'static uint32_t gx_tab[(GMAP_MAX + 1) * 4];\n'
IMPL = r'''// ---- MK8 (toolchain/compute_gpu.py): compute results on the GPU without the heap import (see the module docstring)
#define CWG_MAX 512
#define CWG_RANGE_MAX (8ull << 20)
#define CWG_TOTAL_MAX (32ull << 20)
typedef struct { uint64_t lo, hi, seq; VkBuffer buf; VkDeviceSize off; uint8_t *ptr; VmaAllocation mem; int chunk; } CwgEnt;
static CwgEnt mk8_cwg_ent[CWG_MAX];  // oldest first; [lo, hi) guest addresses
static pthread_mutex_t mk8_cwg_lock = PTHREAD_MUTEX_INITIALIZER;
static VkDescriptorBufferInfo mk8_cwg_fast;  // this dispatch's copies (stage_set binds them as GFAST_BUFFER_INDEX)
static struct { uint64_t lo, hi, off; } mk8_cwg_cur[GMAP_MAX];
static int mk8_cwg_ncur, mk8_cwg_cur_chunk = -1;
static uint8_t *mk8_cwg_cur_ptr;
static bool mk8_cwg_idx;
static uint64_t mk8_cwg_dispatches, mk8_cwg_binds, mk8_cwg_clear_reads, mk8_cwg_chained, mk8_cwg_wb, mk8_cwg_wb_bytes,
                mk8_cwg_in_bytes, mk8_cwg_skipped, mk8_cwg_gx_live;

static int mk8_cwg_enabled(void) {
    static int on = -1;
    if (on < 0) { const char *e = getenv("MK8_CW_GPU"); on = !e || atoi(e) != 0; }
    return on;
}
static int mk8_cwg_chunk(VkBuffer b) {
    for (int i = 0; i < nchunks; i++) if (chunks[i].buf == b) return i;
    return -1;
}
static void mk8_cwg_hold(int c) {  // (render thread: the chunk stays until the pending submission is done)
    uint64_t p = vk_pending_seq();
    if (c >= 0 && c < nchunks && chunks[c].seq < p) chunks[c].seq = p;
}
// Results whose submission is done go back to guest memory, oldest first. Any thread (vk_wait_seq).
static void mk8_cwg_retire(uint64_t done) {
    if (!__atomic_load_n(&mk8_cwg_n, __ATOMIC_ACQUIRE)) return;
    pthread_mutex_lock(&mk8_cwg_lock);
    int k = 0;
    for (int i = 0; i < mk8_cwg_n; i++) {
        CwgEnt *e = &mk8_cwg_ent[i];
        if (e->seq > done) { mk8_cwg_ent[k++] = *e; continue; }
        if (e->mem) vmaInvalidateAllocation(g_vk.vma, e->mem, e->off, e->hi - e->lo);
        memcpy((void *)(uintptr_t)e->lo, e->ptr, e->hi - e->lo);
        mk8_cwg_wb++;
        mk8_cwg_wb_bytes += e->hi - e->lo;
    }
    __atomic_store_n(&mk8_cwg_n, k, __ATOMIC_RELEASE);
    pthread_mutex_unlock(&mk8_cwg_lock);
}
// -2: no live result overlaps [a, a + n); -1: the newest one that does only covers part of it; else that one (whole).
static int mk8_cwg_find_locked(uint64_t a, uint64_t n) {
    for (int i = mk8_cwg_n - 1; i >= 0; i--) {
        const CwgEnt *e = &mk8_cwg_ent[i];
        if (a + n <= e->lo || a >= e->hi) continue;
        return a >= e->lo && a + n <= e->hi ? i : -1;
    }
    return -2;
}
static int mk8_cwg_find(uint64_t a, uint64_t n) {
    if (!__atomic_load_n(&mk8_cwg_n, __ATOMIC_ACQUIRE)) return -2;
    pthread_mutex_lock(&mk8_cwg_lock);
    int k = mk8_cwg_find_locked(a, n);
    pthread_mutex_unlock(&mk8_cwg_lock);
    return k;
}
// May a read of [a, a + n) go ahead without waiting? It overlaps no live result (guest memory is current), or
// (gpu: the draw binds it) the newest result holds all of it.
static bool mk8_cwg_settled(uint64_t a, uint64_t n, bool gpu) {
    if (!mk8_cwg_used || mk8_cwg_unsafe || !n) return false;
    int k = mk8_cwg_find(a, n);
    if (k == -2) { mk8_cwg_clear_reads++; return true; }
    return gpu && k >= 0;
}
// A vertex or index range a live result holds: bind its buffer instead of copying guest memory.
static bool mk8_cwg_bind(uint64_t a, uint64_t n, VkBuffer *buf, VkDeviceSize *off) {
    if (!mk8_cwg_used || !n || !__atomic_load_n(&mk8_cwg_n, __ATOMIC_ACQUIRE)) return false;
    pthread_mutex_lock(&mk8_cwg_lock);
    int k = mk8_cwg_find_locked(a, n);
    if (k >= 0) {
        const CwgEnt *e = &mk8_cwg_ent[k];
        *buf = e->buf;
        *off = e->off + (a - e->lo);
        mk8_cwg_hold(e->chunk);
        mk8_cwg_binds++;
    }
    pthread_mutex_unlock(&mk8_cwg_lock);
    return k >= 0;
}
// gfast_prepare without the import: the dispatch's storage buffers in transient memory, and the table pointing there.
static void mk8_cwg_prepare(VkCommandBuffer cb) {
    mk8_cwg_ncur = 0;
    mk8_cwg_fast = (VkDescriptorBufferInfo){0};
    if (!mk8_cwg_enabled()) return;
    if (!mk8_cwg_used) {
        mk8_cwg_used = true;
        LOG("[vk] compute results stay on the GPU (no heap import): draws bind them, guest memory gets them once done "
            "(MK8_CW_GPU=0: off)\n");
    }
    struct { uint64_t lo, hi; } r[16];
    int n = 0;
    for (int i = 0; i < 16; i++) {
        uint64_t a = st.sbuf[5][i].addr, sz = st.sbuf[5][i].size;
        if (!a || !sz) continue;
        if (a < HEAP_BASE || a - HEAP_BASE + sz > HEAP_MAX || sz > CWG_RANGE_MAX) { mk8_cwg_skipped++; return; }
        uint64_t lo = a & ~3ull, hi = (a + sz + 3) & ~3ull;  // (words: the table finds word offsets)
        int k = n++;
        while (k > 0 && r[k - 1].lo > lo) { r[k] = r[k - 1]; k--; }
        r[k].lo = lo; r[k].hi = hi;
    }
    int m = 0;
    for (int i = 0; i < n; i++) {  // (merged only where they overlap or touch: write-back covers just the buffers)
        if (m && r[i].lo <= r[m - 1].hi) { if (r[i].hi > r[m - 1].hi) r[m - 1].hi = r[i].hi; }
        else r[m++] = r[i];
    }
    if (!m) return;
    uint64_t total = 0;
    for (int i = 0; i < m; i++) total += (r[i].hi - r[i].lo + 255) & ~255ull;
    if (m > GMAP_MAX || total > CWG_TOTAL_MAX) { mk8_cwg_skipped++; return; }
    VkSpan sp = vk_transient(total, 256);
    int ch = mk8_cwg_chunk(sp.buf);
    uint64_t off = 0;
    for (int i = 0; i < m; i++) {
        uint64_t len = r[i].hi - r[i].lo;
        memcpy((uint8_t *)sp.ptr + off, (const void *)(uintptr_t)r[i].lo, len);
        mk8_cwg_cur[i].lo = r[i].lo; mk8_cwg_cur[i].hi = r[i].hi; mk8_cwg_cur[i].off = off;
        gmap_tab[i * 4 + 0] = (uint32_t)(r[i].lo - HEAP_BASE);
        gmap_tab[i * 4 + 1] = (uint32_t)len;
        gmap_tab[i * 4 + 2] = (uint32_t)(off >> 2);
        off += (len + 255) & ~255ull;
    }
    gmap_tab[GMAP_MAX * 4] = (uint32_t)m;
    mk8_cwg_in_bytes += total;
    // What earlier dispatches still hold comes from their copies, oldest first (a barrier between copies that may land
    // on the same bytes), so the newest result always holds everything up to it.
    int copies = 0;
    pthread_mutex_lock(&mk8_cwg_lock);
    for (int k = 0; k < mk8_cwg_n; k++) {
        const CwgEnt *e = &mk8_cwg_ent[k];
        for (int i = 0; i < m; i++) {
            uint64_t lo = e->lo > r[i].lo ? e->lo : r[i].lo, hi = e->hi < r[i].hi ? e->hi : r[i].hi;
            if (lo >= hi) continue;
            if (copies++) vk_full_barrier(cb);
            VkBufferCopy c = {e->off + (lo - e->lo), sp.off + mk8_cwg_cur[i].off + (lo - r[i].lo), hi - lo};
            vkCmdCopyBuffer(cb, e->buf, sp.buf, 1, &c);
            mk8_cwg_hold(e->chunk);
        }
    }
    pthread_mutex_unlock(&mk8_cwg_lock);
    if (copies) { vk_full_barrier(cb); mk8_cwg_chained += copies; }
    mk8_cwg_ncur = m;
    mk8_cwg_cur_chunk = ch;
    mk8_cwg_cur_ptr = sp.ptr;
    mk8_cwg_fast = (VkDescriptorBufferInfo){sp.buf, sp.off, total};
}
// After the dispatch: a storing one's ranges become live results.
static void mk8_cwg_finish(bool store) {
    if (!mk8_cwg_fast.buffer) {
        if (store && mk8_cwg_used) mk8_cwg_unsafe = true;  // (old path for this one: its writes are not tracked)
        return;
    }
    VkDescriptorBufferInfo fast = mk8_cwg_fast;
    mk8_cwg_fast = (VkDescriptorBufferInfo){0};
    mk8_cwg_dispatches++;
    if (!store) return;
    if (__atomic_load_n(&mk8_cwg_n, __ATOMIC_ACQUIRE) + mk8_cwg_ncur > CWG_MAX) {
        wait_why = "compute results (GPU result table full)";
        renderer_flush();  // (writes every result back; this one is not in the table yet)
    }
    VmaAllocation mem = mk8_cwg_cur_chunk >= 0 ? chunks[mk8_cwg_cur_chunk].mem : NULL;
    pthread_mutex_lock(&mk8_cwg_lock);
    int n = mk8_cwg_n;
    for (int i = 0; i < mk8_cwg_ncur && n < CWG_MAX; i++)
        mk8_cwg_ent[n++] = (CwgEnt){mk8_cwg_cur[i].lo, mk8_cwg_cur[i].hi, vk_pending_seq(), fast.buffer,
                                    fast.offset + mk8_cwg_cur[i].off, mk8_cwg_cur_ptr + mk8_cwg_cur[i].off, mem, mk8_cwg_cur_chunk};
    __atomic_store_n(&mk8_cwg_n, n, __ATOMIC_RELEASE);
    pthread_mutex_unlock(&mk8_cwg_lock);
    mk8_cwg_hold(mk8_cwg_cur_chunk);
}

'''

PREPARE_OLD = '    if (!on || !gmem_buf) return;\n    struct { uint64_t lo, hi; } r[16];\n'
PREPARE_NEW = ('    if (!on) return;\n'
               '    if (!gmem_buf) { mk8_cwg_prepare(cb); return; }  // MK8 (toolchain/compute_gpu.py)\n'
               '    struct { uint64_t lo, hi; } r[16];\n')

BIND_OLD = '            bi[n] = b->binding == GFAST_BUFFER_INDEX ? (gx_stage ? gx_fast : gfast_info()) : gmem_desc();\n'
BIND_NEW = ('            bi[n] = b->binding == GFAST_BUFFER_INDEX ? (gx_stage ? gx_fast : mk8_cwg_fast.buffer ? mk8_cwg_fast : gfast_info())\n'
            '                                                     : gmem_desc();  // (compute_gpu.py: mk8_cwg_fast)\n')

FINISH_OLD = ('    vkCmdDispatch(cb, gx, gy, gz);\n'
              '    if (cp->si->uses_gmem_map && cp->si->uses_gmem_store) gfast_finish(cb);\n')
FINISH_NEW = FINISH_OLD + '    mk8_cwg_finish(cp->si->uses_gmem_store);  // MK8 (toolchain/compute_gpu.py)\n'

# Draw-stage storage buffers are copied per draw from guest memory (gfx_gmap): a live result there is not seen yet.
GX_OLD = '        if (!a || !sz || a < HEAP_BASE || a - HEAP_BASE + sz > HEAP_MAX || sz > (8u << 20)) continue;\n'
GX_NEW = GX_OLD + '        if (mk8_cwg_find(a, sz) != -2) mk8_cwg_gx_live++;  // (compute_gpu.py: counted)\n'

STAGE_OLD = '        if (a && mk8_cw_pending(a, s) && !mk8_ubo_direct_ok(a, s)) return true;\n'
STAGE_NEW = '        if (a && mk8_cw_pending(a, s) && !mk8_ubo_direct_ok(a, s) && !mk8_cwg_settled(a, s, false)) return true;\n'

VERTEX_OLD = ('        if (v.addr && mk8_cw_pending(v.addr, v.size ? v.size : 1u << 20) && '
              '!(v.size && mk8_vtx_direct_ok(v.addr, v.size))) why = 1;\n')
VERTEX_NEW = ('        if (v.addr && mk8_cw_pending(v.addr, v.size ? v.size : 1u << 20) && '
              '!(v.size && mk8_vtx_direct_ok(v.addr, v.size)) &&\n'
              '            !mk8_cwg_settled(v.addr, v.size ? v.size : 1u << 20, v.size != 0)) why = 1;  // (compute_gpu.py)\n')

INDEX_OLD = ('        if (mk8_cw_pending(r->x[3], bytes + 4) && !in_place) why = 2;  '
             '// (8-bit, unaligned or expanded on the CPU: copied)\n')
INDEX_NEW = ('        bool gpu_ok = isz > 1 && mode != 6 && mode != 7 && mode != 9 && r->x[3] % isz == 0;  // (compute_gpu.py)\n'
             '        for (int i = 0; i < 16 && gpu_ok; i++) gpu_ok = !st.vbuf[i].addr || st.vbuf[i].size;  '
             '// (copied streams are sized from v.size: the indices on the CPU are stale)\n'
             '        if (mk8_cw_pending(r->x[3], bytes + 4) && !in_place && !mk8_cwg_settled(r->x[3], bytes, gpu_ok)) why = 2;  '
             '// (8-bit, unaligned or expanded on the CPU: copied)\n')

DRAW_INDEX_OLD = '            if (iaddr % isz == 0 && guest_direct(iaddr, (uint64_t)count * isz, &ib.buf, &ib.off)) {\n'
DRAW_INDEX_NEW = ('            mk8_cwg_idx = iaddr % isz == 0 && mk8_cwg_bind(iaddr, (uint64_t)count * isz, &ib.buf, &ib.off);  '
                  '// (compute_gpu.py)\n'
                  '            if (mk8_cwg_idx || (iaddr % isz == 0 && guest_direct(iaddr, (uint64_t)count * isz, &ib.buf, &ib.off))) {\n')

DRAW_RESET_OLD = '    bool use_index = indexed || !native;\n    const void *scan_src = NULL;'
DRAW_RESET_NEW = '    mk8_cwg_idx = false;  // (compute_gpu.py)\n' + DRAW_RESET_OLD

DRAW_VERTEX_OLD = '            if (v.addr && v.size && guest_direct(v.addr, v.size, &dbuf, &doff)) {\n'
DRAW_VERTEX_NEW = ('            if (v.addr && v.size && (mk8_cwg_bind(v.addr, v.size, &dbuf, &doff) ||  // (compute_gpu.py)\n'
                   '                                     guest_direct(v.addr, v.size, &dbuf, &doff))) {\n')

# A CPU copy of pending memory is only unguarded when it overlaps a live result (pages are coarser).
MISSED_OLD = '    if (mk8_cw_any && mk8_cw_pending((uint64_t)(uintptr_t)data, size) && mk8_cw_missed++ < 8)\n'
MISSED_NEW = ('    if (mk8_cw_any && mk8_cw_pending((uint64_t)(uintptr_t)data, size) &&\n'
              '        (!mk8_cwg_used || mk8_cwg_unsafe || mk8_cwg_find((uint64_t)(uintptr_t)data, size) != -2) &&  // (compute_gpu.py)\n'
              '        mk8_cw_missed++ < 8)\n')

NEED_OLD = '            if (v.size && need > v.size) need = v.size;\n'
NEED_NEW = NEED_OLD + '            if (mk8_cwg_idx && v.size) need = v.size;  // (compute_gpu.py: indices from a GPU result)\n'

LOG_OLD = '(unsigned long long)mk8_cw_missed);\n'
LOG_NEW = LOG_OLD + '''            if (mk8_cwg_used && mk8_cw_deferred % 3000 == 0)  // MK8 (toolchain/compute_gpu.py)
                LOG("[mk8] compute results on the GPU: %llu dispatches (%llu KB in, %llu GPU copies from earlier ones, %llu "
                    "kept on the old path), %llu vertex/index binds, %llu reads clear of them, %llu written back (%llu KB), "
                    "%llu draw storage reads of live results, %d live\\n",
                    (unsigned long long)mk8_cwg_dispatches, (unsigned long long)(mk8_cwg_in_bytes >> 10),
                    (unsigned long long)mk8_cwg_chained, (unsigned long long)mk8_cwg_skipped, (unsigned long long)mk8_cwg_binds,
                    (unsigned long long)mk8_cwg_clear_reads, (unsigned long long)mk8_cwg_wb,
                    (unsigned long long)(mk8_cwg_wb_bytes >> 10), (unsigned long long)mk8_cwg_gx_live,
                    __atomic_load_n(&mk8_cwg_n, __ATOMIC_ACQUIRE));
'''

EDITS = [
    (FORWARD_ANCHOR, FORWARD + FORWARD_ANCHOR),
    (WAIT_OLD, WAIT_NEW),
    (SUBMIT_OLD, SUBMIT_NEW),
    (RING_OLD, RING_NEW),
    (CLEAR_OLD, CLEAR_NEW),
    (IMPL_ANCHOR, IMPL + IMPL_ANCHOR),
    (PREPARE_OLD, PREPARE_NEW),
    (BIND_OLD, BIND_NEW),
    (FINISH_OLD, FINISH_NEW),
    (GX_OLD, GX_NEW),
    (STAGE_OLD, STAGE_NEW),
    (VERTEX_OLD, VERTEX_NEW),
    (INDEX_OLD, INDEX_NEW),
    (DRAW_RESET_OLD, DRAW_RESET_NEW),
    (DRAW_INDEX_OLD, DRAW_INDEX_NEW),
    (DRAW_VERTEX_OLD, DRAW_VERTEX_NEW),
    (NEED_OLD, NEED_NEW),
    (MISSED_OLD, MISSED_NEW),
    (LOG_OLD, LOG_NEW),
]


def prepare(runtime):
    path = runtime/'nvn/vulkan/exec.c'
    text = path.read_text(encoding='utf-8')
    for old, _ in EDITS:  # (every boundary checked before anything is written)
        if text.count(old) != 1:
            raise ValueError(f'Compute GPU result boundary changed: {old.strip()[:90]}')
    for old, new in EDITS:
        if text.count(old) != 1:
            raise ValueError(f'Compute GPU result boundary changed: {old.strip()[:90]}')
        text = text.replace(old, new)
    path.write_text(text, encoding='utf-8')
