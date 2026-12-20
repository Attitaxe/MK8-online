"""Graphics pipeline libraries (toolchain/pipeline_library.py): parts shared between pipelines, linked at draws.

The prepared sources are checked (off by default; the draw path unchanged when off; one hook in build_pipeline). The
module's C code then runs in a native harness over a stub vkCreateGraphicsPipelines that checks each part's create
info holds only its subset's members, against stub pipelines that differ in one part's fields at a time: only that
part is built again, and a pipeline links once, from four parts of four kinds, with its program's layout.
No GPU here offers VK_EXT_graphics_pipeline_library, so the Vulkan side itself is not run.
"""
from pathlib import Path
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'toolchain'))
from host import prepare_host_sources
from native import DEFAULT_COMPILER, compiler_env
import pipeline_library

UPSTREAM = ROOT/'upstream/smm2recomp/recomp'
VULKAN_INCLUDE = ROOT/'local/native-tools/deps/packages/ucrt64/include'

HARNESS_HEAD = r'''
#include <pthread.h>
#include <stdatomic.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <vulkan/vulkan.h>
#define LOG(...) printf(__VA_ARGS__)
enum { BUILD_PENDING, BUILD_READY, BUILD_FAILED };
typedef struct BuildJob { void (*fn)(void *); void *arg; struct BuildJob *next; _Atomic int state; } BuildJob;
typedef struct { VkShaderModule vs, fs, gs; VkPipelineLayout layout; } Prog;
static struct { VkDevice dev; VkPipelineCache pcache; } g_vk;
static void run_build(bool translate, BuildJob *j, void (*fn)(void *), void *arg) { (void)translate; (void)j; fn(arg); }
static uint64_t hash_words(uint64_t h, const void *p, size_t n) {
    const uint8_t *b = p;
    for (size_t i = 0; i < n; i++) { h ^= b[i]; h *= 0x100000001B3ull; }
    return h;
}
'''

HARNESS_TAIL = r'''
static int fail_kind = -1;
static int parts[4], links;
static int kind_of(VkGraphicsPipelineLibraryFlagsEXT f) {
    for (int i = 0; i < 4; i++) if (f == mk8_gpl_flag[i]) return i;
    return -1;
}
#define CHECK(c) do { if (!(c)) { printf("check failed line %d: %s\n", __LINE__, #c); exit(1); } } while (0)
static uint64_t next_handle = 0x1000;
VKAPI_ATTR VkResult VKAPI_CALL vkCreateGraphicsPipelines(VkDevice d, VkPipelineCache c, uint32_t n,
        const VkGraphicsPipelineCreateInfo *pi, const VkAllocationCallbacks *a, VkPipeline *out) {
    (void)d; (void)a; CHECK(n == 1);
    const VkBaseInStructure *s = pi->pNext;
    if (s && s->sType == VK_STRUCTURE_TYPE_PIPELINE_LIBRARY_CREATE_INFO_KHR) {  // a link
        const VkPipelineLibraryCreateInfoKHR *li = (const void *)s;
        CHECK(li->libraryCount == 4 && c == VK_NULL_HANDLE && pi->layout && !pi->stageCount);
        CHECK(!(pi->flags & VK_PIPELINE_CREATE_LIBRARY_BIT_KHR));
        int seen = 0;
        for (int i = 0; i < 4; i++) seen |= 1 << (int)((uint64_t)(uintptr_t)li->pLibraries[i] & 3);
        CHECK(seen == 15);
        links++;
        *out = (VkPipeline)(uintptr_t)(next_handle += 4);
        return VK_SUCCESS;
    }
    CHECK(s && s->sType == VK_STRUCTURE_TYPE_GRAPHICS_PIPELINE_LIBRARY_CREATE_INFO_EXT);
    const VkGraphicsPipelineLibraryCreateInfoEXT *gl = (const void *)s;
    CHECK(gl->pNext == (const void *)&rendering);  // build_pipeline's own chain follows
    CHECK(pi->flags & VK_PIPELINE_CREATE_LIBRARY_BIT_KHR);
    CHECK(pi->pDynamicState == &dynamic);
    int k = kind_of(gl->flags);
    CHECK(k >= 0);
    bool vi = k == MK8_GPL_VI, pre = k == MK8_GPL_PRE, fsh = k == MK8_GPL_FS, fo = k == MK8_GPL_FO;
    CHECK(!!pi->pVertexInputState == vi && !!pi->pInputAssemblyState == vi);
    CHECK(!!pi->pViewportState == pre && !!pi->pRasterizationState == pre);
    CHECK(!!pi->pDepthStencilState == fsh && !!pi->pColorBlendState == fo);
    CHECK(!!pi->pMultisampleState == (fsh || fo));
    CHECK(!!pi->layout == (pre || fsh));
    for (uint32_t i = 0; i < pi->stageCount; i++)
        CHECK(fsh ? pi->pStages[i].stage == VK_SHADER_STAGE_FRAGMENT_BIT : pre && pi->pStages[i].stage != VK_SHADER_STAGE_FRAGMENT_BIT);
    CHECK(pi->stageCount == (pre ? (geometry ? 2u : 1u) : fsh ? 1u : 0u));
    if (k == fail_kind) return VK_ERROR_INITIALIZATION_FAILED;
    parts[k]++;
    *out = (VkPipeline)(uintptr_t)((next_handle += 4) | (uint64_t)k);
    return VK_SUCCESS;
}

static PipeKey base(Prog *p) {
    PipeKey k;
    memset(&k, 0, sizeof k);
    k.prog = p;
    k.color[0] = VK_FORMAT_R8G8B8A8_UNORM;
    k.depth = VK_FORMAT_D24_UNORM_S8_UINT;
    k.ncolor = 1;
    k.samples = 1;
    k.attr_mask = 1;
    k.attr_fmt[0] = VK_FORMAT_R32G32B32_SFLOAT;
    k.stride[0] = 12;
    k.used_streams = 1;
    k.blend_on = 1;
    k.blend[0][1] = 4;
    k.topo_class = 2;
    k.poly_fill = 1;
    k.write_mask[0] = 15;
    return k;
}
static int built(void) { return parts[0] + parts[1] + parts[2] + parts[3]; }
static Pipe *pipe_for(PipeKey k) {
    Pipe *pp = calloc(1, sizeof *pp);
    pp->k = k;
    atomic_store(&pp->state, BUILD_PENDING);
    return pp;
}
static void expect(PipeKey k, int vi, int pre, int fs, int fo) {
    int before[4];
    memcpy(before, parts, sizeof before);
    int l = links;
    Pipe *pp = pipe_for(k);
    VkPipeline f = mk8_gpl_fast(pp);
    CHECK(f != VK_NULL_HANDLE && links == l + 1);
    CHECK(parts[0] - before[0] == vi && parts[1] - before[1] == pre && parts[2] - before[2] == fs && parts[3] - before[3] == fo);
    CHECK(mk8_gpl_fast(pp) == f && links == l + 1);  // linked once
}

int main(void) {
    static Prog p1 = {(VkShaderModule)(uintptr_t)0x10, (VkShaderModule)(uintptr_t)0x20, 0, (VkPipelineLayout)(uintptr_t)0x30};
    static Prog p2 = {(VkShaderModule)(uintptr_t)0x11, (VkShaderModule)(uintptr_t)0x21, 0, (VkPipelineLayout)(uintptr_t)0x31};
    static Prog p3 = {(VkShaderModule)(uintptr_t)0x12, (VkShaderModule)(uintptr_t)0x22, (VkShaderModule)(uintptr_t)0x42,
                      (VkPipelineLayout)(uintptr_t)0x32};
    PipeKey a = base(&p1);
    expect(a, 1, 1, 1, 1);                    // a new pipeline: four parts
    PipeKey b = a; b.blend[0][1] = 5;         // blending: the output part only
    expect(b, 0, 0, 0, 1);
    PipeKey c = a; c.prog = &p2;              // another program: its two shader parts
    expect(c, 0, 1, 1, 0);
    PipeKey d = a; d.stride[0] = 16;          // vertex layout: the vertex input part only
    expect(d, 1, 0, 0, 0);
    PipeKey e = a; e.samples = 4;             // multisampling: fragment shader and output parts
    expect(e, 0, 0, 1, 1);
    PipeKey f = a; f.fixed_point_size = 2.0f; // the vertex stage's point size: pre-rasterization only
    expect(f, 0, 1, 0, 0);
    PipeKey g = a; g.depth_clamp = 1;         // rasterization: pre-rasterization only
    expect(g, 0, 1, 0, 0);
    PipeKey h = a; h.color[0] = VK_FORMAT_B8G8R8A8_UNORM;  // a colour format: the output part only
    expect(h, 0, 0, 0, 1);
    PipeKey i = a; i.topo_class = 1;          // topology class: vertex input and pre-rasterization
    expect(i, 1, 1, 0, 0);
    expect(a, 0, 0, 0, 0);                    // the same key again (another pipeline object): parts reused
    geometry = true;
    PipeKey j = a; j.prog = &p3;              // a geometry stage goes with the vertex stage
    expect(j, 0, 1, 1, 0);
    geometry = false;
    fail_kind = MK8_GPL_FO;                   // a part that fails: no link, the draw keeps its old path
    PipeKey m = a; m.write_mask[0] = 7;
    int l = links;
    Pipe *pm = pipe_for(m);
    CHECK(mk8_gpl_fast(pm) == VK_NULL_HANDLE && links == l);
    CHECK(mk8_gpl_fast(pm) == VK_NULL_HANDLE && links == l);  // not built again
    printf("ok parts %d %d %d %d links %d built %d\n", parts[0], parts[1], parts[2], parts[3], links, built());
    return 0;
}
'''

# build_pipeline, reduced to what the library path reads: the complete create info, then the hook.
BUILD_STUB = r'''
static VkPipelineRenderingCreateInfo rendering = {.sType = VK_STRUCTURE_TYPE_PIPELINE_RENDERING_CREATE_INFO};
static VkPipelineDynamicStateCreateInfo dynamic = {.sType = VK_STRUCTURE_TYPE_PIPELINE_DYNAMIC_STATE_CREATE_INFO};
static bool geometry;
static void build_pipeline(void *arg) {
    Pipe *pp = arg;
    PipeKey *k = &pp->k;
    VkPipelineShaderStageCreateInfo stages[3] = {
        {.sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO, .stage = VK_SHADER_STAGE_VERTEX_BIT, .module = k->prog->vs},
        {.sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO, .stage = VK_SHADER_STAGE_FRAGMENT_BIT, .module = k->prog->fs},
        {.sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO, .stage = VK_SHADER_STAGE_GEOMETRY_BIT, .module = k->prog->gs}};
    VkPipelineVertexInputStateCreateInfo vi = {.sType = VK_STRUCTURE_TYPE_PIPELINE_VERTEX_INPUT_STATE_CREATE_INFO};
    VkPipelineInputAssemblyStateCreateInfo ia = {.sType = VK_STRUCTURE_TYPE_PIPELINE_INPUT_ASSEMBLY_STATE_CREATE_INFO};
    VkPipelineViewportStateCreateInfo vs = {.sType = VK_STRUCTURE_TYPE_PIPELINE_VIEWPORT_STATE_CREATE_INFO};
    VkPipelineRasterizationStateCreateInfo rs = {.sType = VK_STRUCTURE_TYPE_PIPELINE_RASTERIZATION_STATE_CREATE_INFO};
    VkPipelineMultisampleStateCreateInfo ms = {.sType = VK_STRUCTURE_TYPE_PIPELINE_MULTISAMPLE_STATE_CREATE_INFO};
    VkPipelineDepthStencilStateCreateInfo ds = {.sType = VK_STRUCTURE_TYPE_PIPELINE_DEPTH_STENCIL_STATE_CREATE_INFO};
    VkPipelineColorBlendStateCreateInfo cb = {.sType = VK_STRUCTURE_TYPE_PIPELINE_COLOR_BLEND_STATE_CREATE_INFO};
    VkGraphicsPipelineCreateInfo pi = {.sType = VK_STRUCTURE_TYPE_GRAPHICS_PIPELINE_CREATE_INFO, .pNext = &rendering,
                                       .stageCount = k->prog->gs ? 3 : 2, .pStages = stages, .pVertexInputState = &vi,
                                       .pInputAssemblyState = &ia, .pViewportState = &vs, .pRasterizationState = &rs,
                                       .pMultisampleState = &ms, .pDepthStencilState = &ds, .pColorBlendState = &cb,
                                       .pDynamicState = &dynamic, .layout = k->prog->layout};
'''


def harness_source():
    lib = pipeline_library
    return (HARNESS_HEAD + lib.PIPE_KEY + lib.PIPE_NEW.split('  //')[0] + '\nbool mk8_gpl_ok = true;\n' + lib.DECL
            + BUILD_STUB + lib.HOOK + '    *(volatile int *)0 = 0;  // (never a complete pipeline here)\n}\n'
            + lib.LIBRARY.replace('extern bool mk8_gpl_ok;', '') + HARNESS_TAIL)


@unittest.skipUnless((UPSTREAM/'runtime').is_dir(), 'Upstream runtime sources required')
class PreparedSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.runtime = prepare_host_sources(UPSTREAM, Path(cls.folder.name))
        cls.exec = (cls.runtime/'nvn/vulkan/exec.c').read_text(encoding='utf-8')
        cls.device = (cls.runtime/'nvn/vulkan/device.c').read_text(encoding='utf-8')

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def test_off_unless_requested_and_supported(self):
        self.assertIn('bool mk8_gpl_want = mk8_gpl_env && *mk8_gpl_env && strcmp(mk8_gpl_env, "0") != 0;', self.device)
        feat = self.device[self.device.index('if (mk8_gpl_want && mk8_gpl_has) {'):]
        self.assertLess(feat.index('if (mk8_gpl_feat.graphicsPipelineLibrary && n_ext + 2 <= sizeof ext / sizeof ext[0]) {'),
                        feat.index('mk8_gpl_ok = true;'))
        self.assertIn('ext[n_ext++] = VK_KHR_PIPELINE_LIBRARY_EXTENSION_NAME;', feat)
        self.assertIn('const char *ext[28];', self.device)
        # Probed before the extension list is freed.
        self.assertLess(self.device.index('has_ext(ep, ne, VK_EXT_GRAPHICS_PIPELINE_LIBRARY_EXTENSION_NAME)'),
                        self.device.index('free(ep);'))

    def test_draw_path_unchanged_when_off(self):
        draw = self.exec[self.exec.index('    VkPipeline mk8_gpl_use = VK_NULL_HANDLE;'):]
        draw = draw[:draw.index('uint64_t prof_td_')]
        self.assertIn('if (mk8_gpl_ok && atomic_load(&pp->state) == BUILD_PENDING) mk8_gpl_use = mk8_gpl_fast(pp);', draw)
        # Off: no stand-in, so the prefetch wait, the ready pipeline and the skip are as before.
        self.assertIn('if (!mk8_gpl_use && shader_mode() == SHADERS_PREFETCH && atomic_load(&pp->state) == BUILD_PENDING) {', draw)
        self.assertIn('if (atomic_load(&pp->state) == BUILD_READY) mk8_gpl_use = pp->pipe;\n    if (!mk8_gpl_use) SKIP_DRAW();', draw)
        self.assertIn('vkCmdBindPipeline(cb, VK_PIPELINE_BIND_POINT_GRAPHICS, mk8_gpl_use)', draw)
        self.assertEqual(self.exec.count('VK_PIPELINE_BIND_POINT_GRAPHICS, pp->pipe'), 0)

    def test_one_hook_before_the_complete_pipeline(self):
        build = self.exec[self.exec.index('static void build_pipeline(void *arg) {'):]
        build = build[:build.index('\n}\n')]
        hook = build.index('if (mk8_gpl_subset) { mk8_gpl_res = mk8_gpl_create(&pi, &mk8_gpl_out); return; }')
        self.assertLess(hook, build.index('mk8_pipe_adopt(k, &pp->pipe)'))
        self.assertLess(hook, build.index('atomic_fetch_add(&stat_compiles, 1)'))
        self.assertEqual(self.exec.count('mk8_gpl_create(&pi'), 1)

    def test_prepare_refuses_twice_and_changed_boundaries(self):
        with self.assertRaises(ValueError):
            pipeline_library.prepare(self.runtime)
        with tempfile.TemporaryDirectory() as folder:
            for name, change in (('field', ('    float fixed_point_size;\n} PipeKey;', '    float fixed_point_size;\n    uint8_t extra;\n} PipeKey;')),
                                 ('constant', ('stages[0].pSpecializationInfo = &point_spec;',
                                               'stages[0].pSpecializationInfo = &point_spec; stages[1].pSpecializationInfo = &point_spec;')),
                                 ('program', ('.depthClampEnable = k->depth_clamp,', '.depthClampEnable = k->depth_clamp || k->prog->vs_uses_vid,'))):
                with self.subTest(name):
                    runtime = Path(folder)/name
                    (runtime/'nvn/vulkan').mkdir(parents=True)
                    exec_c = runtime/'nvn/vulkan/exec.c'
                    # the text prepare sees: the prepared exec.c with the change, without this module's edits
                    original = self.exec_without_library()
                    self.assertEqual(original.count(change[0]), 1)
                    exec_c.write_text(original.replace(change[0], change[1]), encoding='utf-8')
                    (runtime/'nvn/vulkan/device.c').write_text(self.device_without_library(), encoding='utf-8')
                    with self.assertRaises(ValueError):
                        pipeline_library.prepare(runtime)

    @classmethod
    def exec_without_library(cls):
        lib = pipeline_library
        text = cls.exec
        for old, new in ((lib.PIPE_OLD, lib.PIPE_NEW), (lib.DECL_ANCHOR, lib.DECL + lib.DECL_ANCHOR),
                         (lib.HOOK_ANCHOR, lib.HOOK + lib.HOOK_ANCHOR), (lib.LIBRARY_ANCHOR, lib.LIBRARY + lib.LIBRARY_ANCHOR),
                         (lib.DRAW_OLD, lib.DRAW_NEW)):
            assert text.count(new) == 1
            text = text.replace(new, old)
        return text

    @classmethod
    def device_without_library(cls):
        lib = pipeline_library
        text = cls.device
        for old, new in ((lib.DEV_GLOBAL_OLD, lib.DEV_GLOBAL_NEW), (lib.DEV_EXT_ARRAY_OLD, lib.DEV_EXT_ARRAY_NEW),
                         (lib.DEV_HAS_OLD, lib.DEV_HAS_NEW), (lib.DEV_FEAT_OLD, lib.DEV_FEAT_NEW)):
            assert text.count(new) == 1
            text = text.replace(new, old)
        return text

    def test_unprepared_text_prepares_again(self):
        with tempfile.TemporaryDirectory() as folder:
            runtime = Path(folder)/'runtime'
            (runtime/'nvn/vulkan').mkdir(parents=True)
            (runtime/'nvn/vulkan/exec.c').write_text(self.exec_without_library(), encoding='utf-8')
            (runtime/'nvn/vulkan/device.c').write_text(self.device_without_library(), encoding='utf-8')
            pipeline_library.prepare(runtime)
            self.assertEqual((runtime/'nvn/vulkan/exec.c').read_text(encoding='utf-8'), self.exec)
            self.assertEqual((runtime/'nvn/vulkan/device.c').read_text(encoding='utf-8'), self.device)


@unittest.skipUnless(DEFAULT_COMPILER.is_file() and (VULKAN_INCLUDE/'vulkan/vulkan_core.h').is_file(),
                     'Native C compiler and Vulkan headers required')
class PartTests(unittest.TestCase):
    def test_parts_shared_and_linked_once(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder)
            source = out/'harness.c'
            source.write_text(harness_source(), encoding='utf-8')
            exe = out/'harness.exe'
            build = subprocess.run([str(DEFAULT_COMPILER), 'cc', '-target', 'x86_64-windows-gnu', '-O1', '-Wall',
                                    '-Werror=implicit-function-declaration', '-isystem', str(VULKAN_INCLUDE),
                                    str(source), '-o', str(exe)],
                                   env=compiler_env(), capture_output=True, text=True)
            self.assertEqual(build.returncode, 0, build.stderr[-4000:])
            env = {k: v for k, v in os.environ.items() if not k.startswith(('MK8_', 'LARECOMP_'))}
            result = subprocess.run([str(exe)], env=env, capture_output=True, text=True, timeout=60)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn('ok parts 3 6 4 4 links 11', result.stdout)


if __name__ == '__main__':
    unittest.main()
