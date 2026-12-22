"""Graphics pipeline libraries (VK_EXT_graphics_pipeline_library): a draw links its pipeline from parts instead of
being skipped while the whole pipeline builds. Opt-in: MK8_PIPELINE_LIBRARY=1, and only on GPUs that offer it.

A draw whose pipeline is still building is skipped (or, for targets not redrawn every frame, waits for it): on
course entry with warm caches, an Intel UHD 620 created about 800 pipelines in two seconds and skipped about 2,000
draws (roadmap item 6, docs/en/log/performance.md). With libraries, a pipeline is four parts, each built once on the
build queue from the same create info build_pipeline fills, and shared by every pipeline that agrees on that part:

- vertex input interface: attributes, streams, topology class (no shaders);
- pre-rasterization shaders: the program's vertex (and geometry) stage, its point-size constant, rasterization;
- fragment shader: the program's fragment stage, multisampling, depth/stencil formats;
- fragment output interface: colour and depth/stencil formats, blending, write masks, multisampling (no shaders).

When all four parts of a pending pipeline exist, the draw links them (no link-time optimisation: fast) and draws
with the result, while the complete pipeline keeps building on the queue as before and replaces it once ready.
Variants of one program (vertex formats, blending, targets) then share its two shader parts. A part's key is the
pipeline key with the other parts' fields cleared, so anything this module does not know about stays in every key.

Each part is created from build_pipeline's own create info (a thread-local subset turns that call into a library
build), with only the members of its subset, so the linked pipeline has the same state as the complete one.
Linked pipelines and parts live until exit (the executor's pipelines are not freed either). Off, nothing here runs:
the draw takes the same path as before. The GPU log says whether this GPU offers libraries, to collect reports.
"""
import re

PIPE_KEY = '''typedef struct {
    Prog *prog;
    VkFormat color[8], depth, stencil;
    uint32_t ncolor, samples;
    uint32_t attr_fmt[32], attr_off[32], attr_bind[32];
    uint32_t attr_mask;
    uint32_t stride[17], divisor[17], used_streams;
    uint8_t blend[8][8];
    uint8_t blend_on, a2c, topo_class, poly_fill, depth_clamp;
    uint32_t write_mask[8];
    float fixed_point_size;
} PipeKey;
'''

PIPE_OLD = 'typedef struct { PipeKey k; uint64_t hash; VkPipeline pipe; _Atomic int state; BuildJob job; bool async; } Pipe;'
PIPE_NEW = ('typedef struct { PipeKey k; uint64_t hash; VkPipeline pipe; _Atomic int state; BuildJob job; bool async;\n'
            '                 VkPipeline mk8_fast; } Pipe;  // mk8_fast: linked from libraries (toolchain/pipeline_library.py)')

# build_pipeline: the only stage with a specialization constant is the vertex stage (fixed_point_size, a
# pre-rasterization field). A constant on another stage would need its field kept in that part's key.
SPEC_ONLY = 'if (k->fixed_point_size != 0.0f) stages[0].pSpecializationInfo = &point_spec;\n'

HOOK_ANCHOR = '    // MK8 (toolchain/pipeline_warm.py): the same pipeline, built ahead while the course loaded, when it is ready\n'
HOOK = ('    if (mk8_gpl_subset) { mk8_gpl_res = mk8_gpl_create(&pi, &mk8_gpl_out); return; }'
        '  // MK8 (toolchain/pipeline_library.py): one part\n')

DECL_ANCHOR = 'static void build_pipeline(void *arg) {\n'
DECL = '''// MK8 (toolchain/pipeline_library.py): while set, build_pipeline creates that library part, not the pipeline
static _Thread_local VkGraphicsPipelineLibraryFlagsEXT mk8_gpl_subset;
static _Thread_local VkPipeline mk8_gpl_out;
static _Thread_local VkResult mk8_gpl_res;
static VkResult mk8_gpl_create(const VkGraphicsPipelineCreateInfo *full, VkPipeline *out);
'''

LIBRARY = r'''
// MK8 (toolchain/pipeline_library.py): graphics pipeline libraries, fast-linked at draws while a pipeline builds
extern bool mk8_gpl_ok;  // device.c: MK8_PIPELINE_LIBRARY=1 and VK_EXT_graphics_pipeline_library enabled
enum { MK8_GPL_VI, MK8_GPL_PRE, MK8_GPL_FS, MK8_GPL_FO, MK8_GPL_PARTS };
static const VkGraphicsPipelineLibraryFlagsEXT mk8_gpl_flag[MK8_GPL_PARTS] = {
    VK_GRAPHICS_PIPELINE_LIBRARY_VERTEX_INPUT_INTERFACE_BIT_EXT, VK_GRAPHICS_PIPELINE_LIBRARY_PRE_RASTERIZATION_SHADERS_BIT_EXT,
    VK_GRAPHICS_PIPELINE_LIBRARY_FRAGMENT_SHADER_BIT_EXT, VK_GRAPHICS_PIPELINE_LIBRARY_FRAGMENT_OUTPUT_INTERFACE_BIT_EXT};
typedef struct Mk8GplPart {
    PipeKey sub;   // the part's key: the pipeline key with the other parts' fields cleared
    PipeKey k;     // the first pipeline key that asked for it (build_pipeline builds from it)
    uint64_t hash;
    int kind;
    VkPipeline lib;
    _Atomic int state;  // BUILD_PENDING, READY, FAILED
    BuildJob job;
    struct Mk8GplPart *next;
} Mk8GplPart;
#define MK8_GPL_BUCKETS 4096
static Mk8GplPart *mk8_gpl_tab[MK8_GPL_BUCKETS];
static pthread_mutex_t mk8_gpl_lock = PTHREAD_MUTEX_INITIALIZER;
static _Atomic uint64_t mk8_gpl_parts, mk8_gpl_part_fail, mk8_gpl_linked, mk8_gpl_link_fail;

// The part of the complete create info that the subset uses (the rest is left out, not only ignored).
static VkResult mk8_gpl_create(const VkGraphicsPipelineCreateInfo *full, VkPipeline *out) {
    VkGraphicsPipelineLibraryFlagsEXT s = mk8_gpl_subset;
    VkGraphicsPipelineLibraryCreateInfoEXT li = {.sType = VK_STRUCTURE_TYPE_GRAPHICS_PIPELINE_LIBRARY_CREATE_INFO_EXT,
                                                 .pNext = full->pNext, .flags = s};
    VkGraphicsPipelineCreateInfo pi = {.sType = VK_STRUCTURE_TYPE_GRAPHICS_PIPELINE_CREATE_INFO, .pNext = &li,
                                       .flags = full->flags | VK_PIPELINE_CREATE_LIBRARY_BIT_KHR,
                                       .pDynamicState = full->pDynamicState};
    VkPipelineShaderStageCreateInfo st[3];
    uint32_t n = 0;
    for (uint32_t i = 0; i < full->stageCount; i++) {
        bool frag = full->pStages[i].stage == VK_SHADER_STAGE_FRAGMENT_BIT;
        if (frag ? (s & VK_GRAPHICS_PIPELINE_LIBRARY_FRAGMENT_SHADER_BIT_EXT)
                 : (s & VK_GRAPHICS_PIPELINE_LIBRARY_PRE_RASTERIZATION_SHADERS_BIT_EXT))
            if (n < 3) st[n++] = full->pStages[i];
    }
    pi.stageCount = n;
    pi.pStages = n ? st : NULL;
    if (s & VK_GRAPHICS_PIPELINE_LIBRARY_VERTEX_INPUT_INTERFACE_BIT_EXT) {
        pi.pVertexInputState = full->pVertexInputState;
        pi.pInputAssemblyState = full->pInputAssemblyState;
    }
    if (s & VK_GRAPHICS_PIPELINE_LIBRARY_PRE_RASTERIZATION_SHADERS_BIT_EXT) {
        pi.pViewportState = full->pViewportState;
        pi.pRasterizationState = full->pRasterizationState;
        pi.pTessellationState = full->pTessellationState;
        pi.layout = full->layout;
    }
    if (s & VK_GRAPHICS_PIPELINE_LIBRARY_FRAGMENT_SHADER_BIT_EXT) {
        pi.pMultisampleState = full->pMultisampleState;
        pi.pDepthStencilState = full->pDepthStencilState;
        pi.layout = full->layout;
    }
    if (s & VK_GRAPHICS_PIPELINE_LIBRARY_FRAGMENT_OUTPUT_INTERFACE_BIT_EXT) {
        pi.pMultisampleState = full->pMultisampleState;
        pi.pColorBlendState = full->pColorBlendState;
    }
    return vkCreateGraphicsPipelines(g_vk.dev, g_vk.pcache, 1, &pi, NULL, out);
}

static void mk8_gpl_subkey(int kind, const PipeKey *k, PipeKey *s) {
    memcpy(s, k, sizeof *s);
    if (kind != MK8_GPL_PRE && kind != MK8_GPL_FS) s->prog = NULL;
    if (kind != MK8_GPL_VI) {
        memset(s->attr_fmt, 0, sizeof s->attr_fmt);
        memset(s->attr_off, 0, sizeof s->attr_off);
        memset(s->attr_bind, 0, sizeof s->attr_bind);
        s->attr_mask = 0;
        memset(s->stride, 0, sizeof s->stride);
        memset(s->divisor, 0, sizeof s->divisor);
        s->used_streams = 0;
    }
    if (kind != MK8_GPL_VI && kind != MK8_GPL_PRE) s->topo_class = 0;
    if (kind != MK8_GPL_PRE) { s->poly_fill = 0; s->depth_clamp = 0; s->fixed_point_size = 0.0f; }
    if (kind != MK8_GPL_FO) {
        memset(s->blend, 0, sizeof s->blend);
        s->blend_on = 0;
        memset(s->write_mask, 0, sizeof s->write_mask);
    }
    if (kind != MK8_GPL_FO && kind != MK8_GPL_FS) {
        memset(s->color, 0, sizeof s->color);
        s->depth = s->stencil = 0;
        s->ncolor = 0;
        s->samples = 0;
        s->a2c = 0;
    }
    if (kind == MK8_GPL_FS) { memset(s->color, 0, sizeof s->color); s->ncolor = 0; }
}

static void mk8_gpl_build(void *arg) {  // (build queue)
    Mk8GplPart *e = arg;
    Pipe tmp;
    memset(&tmp, 0, sizeof tmp);
    tmp.k = e->k;
    mk8_gpl_subset = mk8_gpl_flag[e->kind];
    mk8_gpl_out = VK_NULL_HANDLE;
    mk8_gpl_res = VK_ERROR_UNKNOWN;
    build_pipeline(&tmp);
    mk8_gpl_subset = 0;
    bool ok = mk8_gpl_res == VK_SUCCESS && mk8_gpl_out;
    e->lib = ok ? mk8_gpl_out : VK_NULL_HANDLE;
    atomic_fetch_add(ok ? &mk8_gpl_parts : &mk8_gpl_part_fail, 1);
    if (!ok) {
        static _Atomic int logged;
        if (atomic_fetch_add(&logged, 1) < 5) LOG("[mk8] pipeline library part %d failed: %d\n", e->kind, mk8_gpl_res);
    }
    atomic_store(&e->state, ok ? BUILD_READY : BUILD_FAILED);
}

// The part, when it is built; otherwise asks for it (once) and returns no handle.
static VkPipeline mk8_gpl_part(int kind, const PipeKey *k) {
    PipeKey s;
    mk8_gpl_subkey(kind, k, &s);
    uint64_t h = hash_words(0x6d6b38676c000000ull + (uint64_t)kind, &s, sizeof s);
    bool submit = false;
    pthread_mutex_lock(&mk8_gpl_lock);
    Mk8GplPart **b = &mk8_gpl_tab[h % MK8_GPL_BUCKETS], *e = *b;
    for (; e; e = e->next) if (e->kind == kind && e->hash == h && !memcmp(&e->sub, &s, sizeof s)) break;
    if (!e && (e = calloc(1, sizeof *e))) {
        e->sub = s;
        e->k = *k;
        e->hash = h;
        e->kind = kind;
        atomic_store(&e->state, BUILD_PENDING);
        e->next = *b;
        *b = e;
        submit = true;
    }
    pthread_mutex_unlock(&mk8_gpl_lock);
    if (!e) return VK_NULL_HANDLE;
    if (submit) run_build(false, &e->job, mk8_gpl_build, e);
    return atomic_load(&e->state) == BUILD_READY ? e->lib : VK_NULL_HANDLE;
}

// A pending pipeline's stand-in: its four parts linked, once they are all built.
static VkPipeline mk8_gpl_fast(Pipe *pp) {
    VkPipeline f = __atomic_load_n(&pp->mk8_fast, __ATOMIC_ACQUIRE);
    if (f) return f;
    VkPipeline libs[MK8_GPL_PARTS];
    bool all = true;
    for (int i = 0; i < MK8_GPL_PARTS; i++) all &= (libs[i] = mk8_gpl_part(i, &pp->k)) != VK_NULL_HANDLE;
    if (!all) return VK_NULL_HANDLE;
    VkPipelineLibraryCreateInfoKHR li = {.sType = VK_STRUCTURE_TYPE_PIPELINE_LIBRARY_CREATE_INFO_KHR,
                                         .libraryCount = MK8_GPL_PARTS, .pLibraries = libs};
    VkGraphicsPipelineCreateInfo pi = {.sType = VK_STRUCTURE_TYPE_GRAPHICS_PIPELINE_CREATE_INFO, .pNext = &li,
                                       .layout = pp->k.prog->layout};
    pthread_mutex_lock(&mk8_gpl_lock);
    f = pp->mk8_fast;
    VkResult r = VK_SUCCESS;
    if (!f) {
        r = vkCreateGraphicsPipelines(g_vk.dev, VK_NULL_HANDLE, 1, &pi, NULL, &f);
        if (r == VK_SUCCESS) __atomic_store_n(&pp->mk8_fast, f, __ATOMIC_RELEASE);
        else f = VK_NULL_HANDLE;
    }
    pthread_mutex_unlock(&mk8_gpl_lock);
    uint64_t n = atomic_fetch_add(r == VK_SUCCESS ? &mk8_gpl_linked : &mk8_gpl_link_fail, 1) + 1;
    if (r != VK_SUCCESS ? n <= 5 : (n == 1 || n % 500 == 0))
        LOG("[mk8] pipeline libraries: %llu linked at draws (%llu failed), %llu parts built (%llu failed)\n",
            (unsigned long long)atomic_load(&mk8_gpl_linked), (unsigned long long)atomic_load(&mk8_gpl_link_fail),
            (unsigned long long)atomic_load(&mk8_gpl_parts), (unsigned long long)atomic_load(&mk8_gpl_part_fail));
    return f;
}
'''

LIBRARY_ANCHOR = '\n#ifdef __linux__\n#include <unistd.h>\n#elif defined(_WIN32)\n'

DRAW_OLD = '''    if (shader_mode() == SHADERS_PREFETCH && atomic_load(&pp->state) == BUILD_PENDING) {
        while (atomic_load(&pp->job.state) == JOB_IDLE) sched_yield();  // (put in the table just before it's queued)
        MK8_DP_CALL(MK8_DP_WAIT, mk8_job_ready(g_wq, &pp->job));  // (toolchain/shader_budget.py: the draw is skipped below if it isn't ready)
    }
    if (atomic_load(&pp->state) != BUILD_READY) SKIP_DRAW();
    ss_enabled();
    if (ss_need(SS_PIPE, ss.pipe == pp->pipe)) { ss.pipe = pp->pipe; MK8_DP_CALL(MK8_DP_RECORD, vkCmdBindPipeline(cb, VK_PIPELINE_BIND_POINT_GRAPHICS, pp->pipe)); }
'''
DRAW_NEW = '''    // MK8 (toolchain/pipeline_library.py): while the pipeline builds, its parts linked (no wait, no skip)
    VkPipeline mk8_gpl_use = VK_NULL_HANDLE;
    if (mk8_gpl_ok && atomic_load(&pp->state) == BUILD_PENDING) mk8_gpl_use = mk8_gpl_fast(pp);
    if (!mk8_gpl_use && shader_mode() == SHADERS_PREFETCH && atomic_load(&pp->state) == BUILD_PENDING) {
        while (atomic_load(&pp->job.state) == JOB_IDLE) sched_yield();  // (put in the table just before it's queued)
        MK8_DP_CALL(MK8_DP_WAIT, mk8_job_ready(g_wq, &pp->job));  // (toolchain/shader_budget.py: the draw is skipped below if it isn't ready)
    }
    if (atomic_load(&pp->state) == BUILD_READY) mk8_gpl_use = pp->pipe;
    if (!mk8_gpl_use) SKIP_DRAW();
    ss_enabled();
    if (ss_need(SS_PIPE, ss.pipe == mk8_gpl_use)) { ss.pipe = mk8_gpl_use; MK8_DP_CALL(MK8_DP_RECORD, vkCmdBindPipeline(cb, VK_PIPELINE_BIND_POINT_GRAPHICS, mk8_gpl_use)); }
'''

DEV_GLOBAL_OLD = 'bool mk8_cond_render;  // MK8 (toolchain/conditional_gpu.py)\n'
DEV_GLOBAL_NEW = DEV_GLOBAL_OLD + 'bool mk8_gpl_ok;  // MK8 (toolchain/pipeline_library.py)\n'
DEV_EXT_ARRAY_OLD = '    const char *ext[24];\n'
DEV_EXT_ARRAY_NEW = '    const char *ext[28];\n'
DEV_HAS_OLD = '                      has_ext(ep, ne, VK_EXT_CONDITIONAL_RENDERING_EXTENSION_NAME);\n'
DEV_HAS_NEW = DEV_HAS_OLD + '''    const char *mk8_gpl_env = getenv("MK8_PIPELINE_LIBRARY");  // MK8 (toolchain/pipeline_library.py)
    bool mk8_gpl_want = mk8_gpl_env && *mk8_gpl_env && strcmp(mk8_gpl_env, "0") != 0;
    bool mk8_gpl_has = has_ext(ep, ne, VK_KHR_PIPELINE_LIBRARY_EXTENSION_NAME) &&
                       has_ext(ep, ne, VK_EXT_GRAPHICS_PIPELINE_LIBRARY_EXTENSION_NAME);
'''
DEV_FEAT_OLD = '    VkPhysicalDeviceConditionalRenderingFeaturesEXT mk8_cr_feat = {\n'
DEV_FEAT_NEW = '''    VkPhysicalDeviceGraphicsPipelineLibraryFeaturesEXT mk8_gpl_feat = {
        .sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_GRAPHICS_PIPELINE_LIBRARY_FEATURES_EXT};
    if (mk8_gpl_want && mk8_gpl_has) {  // MK8 (toolchain/pipeline_library.py)
        VkPhysicalDeviceFeatures2 mk8_gpl_query = {.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FEATURES_2, .pNext = &mk8_gpl_feat};
        vkGetPhysicalDeviceFeatures2(g_vk.phys, &mk8_gpl_query);
        if (mk8_gpl_feat.graphicsPipelineLibrary && n_ext + 2 <= sizeof ext / sizeof ext[0]) {
            mk8_gpl_feat.pNext = f.pNext;
            f.pNext = &mk8_gpl_feat;
            ext[n_ext++] = VK_KHR_PIPELINE_LIBRARY_EXTENSION_NAME;
            ext[n_ext++] = VK_EXT_GRAPHICS_PIPELINE_LIBRARY_EXTENSION_NAME;
            mk8_gpl_ok = true;
        }
    }
    LOG("[mk8] pipeline libraries: %s\\n", mk8_gpl_ok ? "on (linked at draws while pipelines build)" :
        mk8_gpl_want ? (mk8_gpl_has ? "unavailable (feature off or no room)" : "unavailable on this GPU") :
        mk8_gpl_has ? "off (this GPU has them: MK8_PIPELINE_LIBRARY=1)" : "off (this GPU has none)");
''' + DEV_FEAT_OLD


def replace(text, old, new, name):
    if text.count(old) != 1:
        raise ValueError(f'Pipeline library boundary changed: {name}')
    return text.replace(old, new)


def prepare(runtime):
    path = runtime/'nvn/vulkan/exec.c'
    text = path.read_text(encoding='utf-8')
    if 'mk8_gpl_fast' in text:
        raise ValueError('Pipeline libraries already prepared')
    # Part keys clear fields by name: a PipeKey with other fields would need them sorted into parts.
    if text.count(PIPE_KEY) != 1:
        raise ValueError('Pipeline library boundary changed: PipeKey fields')
    body = text[text.index(DECL_ANCHOR):text.index(HOOK_ANCHOR)]
    if body.count('pSpecializationInfo') != 1 or SPEC_ONLY not in body:
        raise ValueError('Pipeline library boundary changed: specialization constants')
    # Parts without a program (vertex input, fragment output) are shared between programs: the create info may read
    # the program only for its stages and layout.
    if not set(re.findall(r'k->prog->(\w+)', body)) <= {'vs', 'fs', 'gs', 'layout'} or 'pr->' in body:
        raise ValueError('Pipeline library boundary changed: program state in the create info')
    text = replace(text, PIPE_OLD, PIPE_NEW, 'Pipe')
    text = replace(text, DECL_ANCHOR, DECL + DECL_ANCHOR, 'declarations')
    text = replace(text, HOOK_ANCHOR, HOOK + HOOK_ANCHOR, 'library build')
    text = replace(text, LIBRARY_ANCHOR, LIBRARY + LIBRARY_ANCHOR, 'library parts')
    text = replace(text, DRAW_OLD, DRAW_NEW, 'draw pipeline')
    path.write_text(text, encoding='utf-8')
    device = runtime/'nvn/vulkan/device.c'
    setup = device.read_text(encoding='utf-8')
    setup = replace(setup, DEV_GLOBAL_OLD, DEV_GLOBAL_NEW, 'device global')
    setup = replace(setup, DEV_EXT_ARRAY_OLD, DEV_EXT_ARRAY_NEW, 'extension array')
    setup = replace(setup, DEV_HAS_OLD, DEV_HAS_NEW, 'extension probe')
    setup = replace(setup, DEV_FEAT_OLD, DEV_FEAT_NEW, 'feature chain')
    device.write_text(setup, encoding='utf-8')
