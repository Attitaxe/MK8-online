"""Compile a program's stages through runtime/mk8/graphics/stage_compile.c: cached stages first, two new ones at once.

Upstream compile_program turned the vertex, fragment and geometry GLSL into SPIR-V one after the other. With the
SPIR-V pack (toolchain/spirv_pack.py) a cached stage costs ~0.2 ms, but a stage met for the first time is compiled by
shaderc in 70-110 ms, and a new program usually brings a new vertex and a new fragment stage. mk8_program_spirv looks
every stage up first and, when both must be compiled, compiles the fragment one on an idle helper thread meanwhile;
the SPIR-V is the same. It also keeps each stage's pack identity in the program (Prog.mk8_spv), which the pipeline
warm-up records (toolchain/pipeline_warm.py). MK8_PARALLEL_STAGES=0: one after the other.
"""

PROG_END = "    struct PipeReq *waiting;  // pipelines the prefetch scan wants once it's compiled (g_wait_lock)\n} Prog;\n"
PROG_END_NEW = (
    "    struct PipeReq *waiting;  // pipelines the prefetch scan wants once it's compiled (g_wait_lock)\n"
    "    uint64_t mk8_spv[3][2];  // MK8 (toolchain/stage_compile.py): each stage's SPIR-V pack key and source check\n"
    "} Prog;\n"
)
STAGES = """    size_t nv = 0, nf = 0;
    uint32_t *sv = vk_glsl_to_spirv(p->vi->msl, STAGE_VERTEX, "vs", &nv);
    uint32_t *sf = sv ? vk_glsl_to_spirv(p->fi->msl, STAGE_FRAGMENT, "fs", &nf) : NULL;
    size_t ng = 0;
    uint32_t *sg = sf && p->gi ? vk_glsl_to_spirv(p->gi->msl, STAGE_GEOMETRY, "gs", &ng) : NULL;
"""
STAGES_NEW = """    // MK8 (toolchain/stage_compile.py): cached stages first; a new vertex and fragment stage compiled at once
    const char *mk8_src[3] = {p->vi->msl, p->fi->msl, p->gi ? p->gi->msl : NULL};
    uint32_t *mk8_out[3];
    size_t mk8_n[3];
    mk8_program_spirv(mk8_src, mk8_out, mk8_n, p->mk8_spv);
    size_t nv = mk8_n[0], nf = mk8_n[1], ng = mk8_n[2];
    uint32_t *sv = mk8_out[0], *sf = mk8_out[1], *sg = mk8_out[2];
"""
COMPILE = "static void compile_program(void *arg) {\n"
DECLARATION = (
    "void mk8_program_spirv(const char *src[3], uint32_t *out[3], size_t n[3], uint64_t id[3][2]);"
    "  // MK8 (toolchain/stage_compile.py)\n"
)


def prepare(runtime):
    path = runtime / "nvn/vulkan/exec.c"
    text = path.read_text(encoding="utf-8")
    if "mk8_program_spirv" in text:
        return
    for old in (PROG_END, STAGES, COMPILE):
        if text.count(old) != 1:
            raise ValueError(f"Stage compile boundary changed: nvn/vulkan/exec.c ({old.strip()[:60]})")
    text = (
        text.replace(PROG_END, PROG_END_NEW, 1)
        .replace(STAGES, STAGES_NEW, 1)
        .replace(COMPILE, DECLARATION + COMPILE, 1)
    )
    path.write_text(text, encoding="utf-8")
