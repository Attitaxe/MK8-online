"""Keep compiled SPIR-V in one pack file instead of a file per shader (runtime/mk8/graphics/spirv_pack.c).

The upstream cache (nvn/vulkan/shaders.c) opens cache/spirv/<hash>.spv for each stage of each program and touches
it so its pruning keeps it. On a UHD 620 laptop (Windows 10, 20/12/2026) those reads cost 1 ms each on entering a
course (597 ms of build-thread time for 602 reads, more than the 147 ms the driver spent creating the 511 pipelines
from its warm cache) and 5-50 ms each during the race, where draws wait for or skip a program while it builds. The
pack is opened once and indexed in memory; a shader it does not have is still looked for in cache/spirv/ (an earlier
version's cache) and moved into the pack. MK8_SPIRV_PACK=0 keeps the per-file cache.

vk_spirv_lookup is the same lookup without the compile: toolchain/stage_compile.py asks it first, so that it knows
which stages of a program must be compiled from GLSL before compiling any.
"""

INCLUDE = '#include "../framegen.h"\n'
DECLARATIONS = INCLUDE + (
    "// MK8 (toolchain/spirv_pack.py): one pack file in place of a file per shader (runtime/mk8/graphics/spirv_pack.c)\n"
    "bool mk8_spirv_pack_on(void);\n"
    "uint32_t *mk8_spirv_load(uint64_t key, const char *src, int stage, size_t *nwords);\n"
    "bool mk8_spirv_store(uint64_t key, const char *src, int stage, const uint32_t *spv, size_t nwords, bool from_folder);\n"
    "bool mk8_spirv_has(uint64_t key);\n"
)
GLSL_TO_SPIRV = "uint32_t *vk_glsl_to_spirv(const char *src, int stage, const char *name, size_t *nwords) {\n"
LOOKUP = (
    "// MK8 (toolchain/spirv_pack.py): the cache's answer alone, never a compile (NULL: not cached, or no cache)\n"
    "uint32_t *vk_spirv_lookup(const char *src, int stage, size_t *nwords) {\n"
    "    static int nocache = -1;\n"
    "    if (nocache < 0) nocache = getenv(\"LARECOMP_VK_NO_SPIRV_CACHE\") != NULL;\n"
    "    if (nocache) return NULL;\n"
    "    uint64_t h = src_hash(src, stage);\n"
    "    uint32_t *out = mk8_spirv_load(h, src, stage, nwords);\n"
    "    if (out) return out;\n"
    "    out = cache_load(h, nwords);\n"
    "    if (out && mk8_spirv_pack_on()) mk8_spirv_store(h, src, stage, out, *nwords, true);\n"
    "    return out;\n"
    "}\n\n"
)
LOAD = "    uint32_t *out = nocache ? NULL : cache_load(h, nwords);\n    if (out) return out;\n"
LOAD_PACKED = (
    "    // MK8 (toolchain/spirv_pack.py): the pack first; a file an earlier version kept moves into it\n"
    "    uint32_t *out = nocache ? NULL : mk8_spirv_load(h, src, stage, nwords);\n"
    "    if (out) return out;\n"
    "    out = nocache ? NULL : cache_load(h, nwords);\n"
    "    if (out) { if (mk8_spirv_pack_on()) mk8_spirv_store(h, src, stage, out, *nwords, true); return out; }\n"
)
STORE = "        if (!nocache) cache_store(h, out, *nwords);\n"
STORE_PACKED = (
    "        // MK8 (toolchain/spirv_pack.py): into the pack; its own file only when the pack is off or cannot take it\n"
    "        if (!nocache && !mk8_spirv_store(h, src, stage, out, *nwords, false)) cache_store(h, out, *nwords);\n"
)
CACHED = "bool vk_spirv_cached(const char *src, int stage) {  // (the compile-ahead: already in cache/spirv)\n"
CACHED_PACKED = CACHED + (
    "    if (mk8_spirv_has(src_hash(src, stage))) return true;  // MK8 (toolchain/spirv_pack.py)\n"
)


def prepare(runtime):
    path = runtime / "nvn/vulkan/shaders.c"
    text = path.read_text(encoding="utf-8")
    if "mk8_spirv_load" in text:
        return
    for old in (INCLUDE, LOAD, STORE, CACHED, GLSL_TO_SPIRV):
        if text.count(old) != 1:
            raise ValueError(f"SPIR-V pack boundary changed: nvn/vulkan/shaders.c ({old.strip()[:60]})")
    text = (
        text.replace(INCLUDE, DECLARATIONS, 1)
        .replace(LOAD, LOAD_PACKED, 1)
        .replace(STORE, STORE_PACKED, 1)
        .replace(CACHED, CACHED_PACKED, 1)
        .replace(GLSL_TO_SPIRV, LOOKUP + GLSL_TO_SPIRV, 1)
    )
    path.write_text(text, encoding="utf-8")
