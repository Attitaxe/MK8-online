"""Keep Maxwell -> GLSL translations on disk between sessions (runtime/mk8/graphics/translation_cache.c).

Only SPIR-V and pipelines were kept, so each session translated every shader again the first time it showed. The
prefetch scan waits for that translation on the frame path: with a warm cache, a race still had 16-19 frames with
over 5 ms of prefetch and 7 over 10 ms (14/11/2026). The four translations of the Vulkan backend (the three stages of
a program and compute shaders) go through mk8_translate_cached, which reads a stored translation from
cache/xlate.pack (one file, opened once, indexed in memory: a file per shader cost 0.2-0.6 ms to open) or translates and
appends it. translate.c is unchanged (tests compile it alone); the compile-ahead (ahead.c, off for MK8) is unchanged.
MK8_TRANSLATION_CACHE=0 turns it off.
"""

CALL = "= maxwell_translate("
BOUNDARY = "static pthread_mutex_t translate_lock = PTHREAD_MUTEX_INITIALIZER;"
DECLARATION = (
    "// MK8 (toolchain/translation_cache.py): maxwell_translate, read from cache/xlate when this runtime stored it\n"
    "ShaderInfo *mk8_translate_cached(const uint8_t *blob, size_t max_size, int stage, const ShaderKey *key);\n"
    "// MK8 (toolchain/translation_cache.py): pack lookup without translating (NULL on a miss); hits need no translator lock\n"
    "ShaderInfo *mk8_translate_lookup(const uint8_t *blob, size_t max_size, int stage, const ShaderKey *key);\n"
)


LOCKED_PROGRAM = """    pthread_mutex_lock(&translate_lock);
    if (p->code[2]) p->vkey.vs_fn = 1;  // (a geometry stage follows: it applies the clip-space epilogue)
    p->vi = mk8_translate_cached((const uint8_t *)(uintptr_t)p->code[0], p->cmax[0], STAGE_VERTEX, &p->vkey);
    uint32_t to_fs = p->vi->out_mask;  // varyings the fragment stage gets
    if (p->vi->msl && p->code[2]) {
        p->gkey = p->vkey;
        p->gkey.vs_fn = 0;
        p->gkey.vs_out_mask = p->vi->out_mask;
        p->gi = mk8_translate_cached((const uint8_t *)(uintptr_t)p->code[2], p->cmax[2], STAGE_GEOMETRY, &p->gkey);
        to_fs = p->gi->out_mask;
    }
    if (p->vi->msl && (!p->gi || p->gi->msl)) {
        p->fkey.vs_out_mask = to_fs;
        p->fi = mk8_translate_cached((const uint8_t *)(uintptr_t)p->code[1], p->cmax[1], STAGE_FRAGMENT, &p->fkey);
    }
    pthread_mutex_unlock(&translate_lock);"""


HOISTED_PROGRAM = """    // MK8 (toolchain/translation_cache.py): cache hits need no translator, so look each stage up outside
    // translate_lock; only a miss takes the lock (double-checked through the pack: two threads racing a
    // first-seen shader translate it once). Stage order is kept: each vs_out_mask key needs the stage before.
    if (p->code[2]) p->vkey.vs_fn = 1;  // (a geometry stage follows: it applies the clip-space epilogue)
    p->vi = mk8_translate_lookup((const uint8_t *)(uintptr_t)p->code[0], p->cmax[0], STAGE_VERTEX, &p->vkey);
    if (!p->vi) {
        pthread_mutex_lock(&translate_lock);
        p->vi = mk8_translate_cached((const uint8_t *)(uintptr_t)p->code[0], p->cmax[0], STAGE_VERTEX, &p->vkey);
        pthread_mutex_unlock(&translate_lock);
    }
    uint32_t to_fs = p->vi->out_mask;  // varyings the fragment stage gets
    if (p->vi->msl && p->code[2]) {
        p->gkey = p->vkey;
        p->gkey.vs_fn = 0;
        p->gkey.vs_out_mask = p->vi->out_mask;
        p->gi = mk8_translate_lookup((const uint8_t *)(uintptr_t)p->code[2], p->cmax[2], STAGE_GEOMETRY, &p->gkey);
        if (!p->gi) {
            pthread_mutex_lock(&translate_lock);
            p->gi = mk8_translate_cached((const uint8_t *)(uintptr_t)p->code[2], p->cmax[2], STAGE_GEOMETRY, &p->gkey);
            pthread_mutex_unlock(&translate_lock);
        }
        to_fs = p->gi->out_mask;
    }
    if (p->vi->msl && (!p->gi || p->gi->msl)) {
        p->fkey.vs_out_mask = to_fs;
        p->fi = mk8_translate_lookup((const uint8_t *)(uintptr_t)p->code[1], p->cmax[1], STAGE_FRAGMENT, &p->fkey);
        if (!p->fi) {
            pthread_mutex_lock(&translate_lock);
            p->fi = mk8_translate_cached((const uint8_t *)(uintptr_t)p->code[1], p->cmax[1], STAGE_FRAGMENT, &p->fkey);
            pthread_mutex_unlock(&translate_lock);
        }
    }"""


LOCKED_COMPUTE = """    pthread_mutex_lock(&translate_lock);
    cp->si = mk8_translate_cached((const uint8_t *)(uintptr_t)ss->code_addr, ss->const_offset ? ss->const_offset : 0x10000, STAGE_COMPUTE, &k);
    pthread_mutex_unlock(&translate_lock);"""


HOISTED_COMPUTE = """    // MK8 (toolchain/translation_cache.py): compute translations join the same hoist: the game thread only
    // takes translate_lock when the pack misses.
    cp->si = mk8_translate_lookup((const uint8_t *)(uintptr_t)ss->code_addr, ss->const_offset ? ss->const_offset : 0x10000, STAGE_COMPUTE, &k);
    if (!cp->si) {
        pthread_mutex_lock(&translate_lock);
        cp->si = mk8_translate_cached((const uint8_t *)(uintptr_t)ss->code_addr, ss->const_offset ? ss->const_offset : 0x10000, STAGE_COMPUTE, &k);
        pthread_mutex_unlock(&translate_lock);
    }"""


def prepare(runtime):
    path = runtime / "nvn/vulkan/exec.c"
    text = path.read_text(encoding="utf-8")
    if (
        text.count(CALL) != 4
        or text.count(BOUNDARY) != 1
        or "mk8_translate_cached" in text
    ):
        raise ValueError("Translation cache boundary changed: nvn/vulkan/exec.c")
    text = text.replace(CALL, "= mk8_translate_cached(").replace(
        BOUNDARY, DECLARATION + BOUNDARY
    )
    if text.count(LOCKED_PROGRAM) != 1 or text.count(LOCKED_COMPUTE) != 1:
        raise ValueError("Translation lock hoist boundary changed: nvn/vulkan/exec.c")
    text = text.replace(LOCKED_PROGRAM, HOISTED_PROGRAM).replace(
        LOCKED_COMPUTE, HOISTED_COMPUTE
    )
    # Cache keys read the heap bounds on multiple threads. Set them before workers start.
    bounds = "    maxwell_gmem_base = HEAP_BASE;\n    maxwell_gmem_size = HEAP_MAX;\n"
    init = "void vk_exec_init(void) {\n"
    ahead = runtime / "nvn/vulkan/ahead.c"
    worker = ahead.read_text(encoding="utf-8")
    old = bounds.replace("HEAP_BASE;", "HEAP_BASE;  // (as the game's translations: the bounds appear in the sources)")
    if text.count(bounds) != 2 or text.count(init) != 1 or worker.count(old) != 1:
        raise ValueError("Translation heap initialization boundary changed")
    text = text.replace(bounds, "").replace(init, init + bounds)
    ahead.write_text(worker.replace(old, ""), encoding="utf-8")
    path.write_text(text, encoding="utf-8")
