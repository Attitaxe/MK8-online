"""Occlusion conditions evaluated on the GPU (toolchain/conditional_gpu.py)."""
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'toolchain'))
import conditional_gpu
from host import prepare_host_sources
from native import DEFAULT_COMPILER, cflags, compiler_env

CLANG = shutil.which('clang-18') or shutil.which('clang')
LAVAPIPE = Path('/usr/share/vulkan/icd.d/lvp_icd.x86_64.json')
if not LAVAPIPE.is_file():
    LAVAPIPE = LAVAPIPE.with_name('lvp_icd.json')
UPSTREAM = ROOT/'upstream/smm2recomp/recomp'
TOOLS = Path(os.environ.get('MK8_NATIVE_TOOLS') or ROOT/'local/native-tools')  # (a worktree may use the main checkout's)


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

    def test_conditional_enable_tries_gpu_before_waiting(self):
        cond = self.exec[self.exec.index('        case CMD_SET_RENDER_ENABLE:'):self.exec.index('        case CMD_REPORT_VALUE:')]
        self.assertLess(cond.index('mk8_cr_try(q, r->x[0])'), cond.index('mk8_oq_wait_pair(q);'))
        self.assertIn('mk8_cr_live = false;\n                st.render_off = !r->x[0];', cond)

    def test_draws_are_predicated_and_clears_decide_on_cpu(self):
        draw = self.exec[self.exec.index('const bool mk8_cr_on = mk8_cr_draw_begin(cb);'):]
        loop_end = draw.index('mk8_blur_sequence = pending_blur;\n    }\n')
        self.assertIn('vkCmdDraw', draw[:loop_end])
        self.assertTrue(draw[loop_end:].split('\n')[2].strip() == 'if (mk8_cr_on) mk8_cr_pend(cb);')
        for case in ('        case CMD_CLEAR_COLOR: {\n', '        case CMD_CLEAR_DEPTH_STENCIL:\n'):
            body = self.exec[self.exec.index(case):]
            self.assertTrue(body.split('\n')[1].strip().startswith('st.render_off = mk8_cr_cpu_render_off(st.render_off);'))
        self.assertIn('mk8_cr_slot_begin(s->main, cur_sub);', self.exec)
        self.assertIn('    memset(&st, 0, sizeof st);\n    st.pipe_revision = pipe_revision;\n    mk8_cr_live = false;\n', self.exec)

    def test_mode_mapping_matches_cpu_path(self):
        # CPU path: render_off = mode == 0 ? !eq : eq. GPU: mode 0 is inverted (render when no samples passed).
        self.assertIn('mk8_cr_inv = mode == 0;', self.exec)
        self.assertIn('return mk8_cr_inv ? !eq : eq;', self.exec)
        self.assertIn('mk8_cr_inv ? VK_CONDITIONAL_RENDERING_INVERTED_BIT_EXT : 0', self.exec)

    def test_only_one_query_between_reports_is_eligible(self):
        body = self.exec[self.exec.index('static bool mk8_cr_try('):self.exec.index('static bool mk8_cr_draw_begin(')]
        self.assertIn('o->rep_after[hi] == query + 1 && query < o->n', body)
        self.assertIn('if (!o->rep_out[k]) reset = true;', body)
        self.assertIn('if (!pending) return false;', body)

    def test_known_difference_skips_the_wait(self):
        cond = self.exec[self.exec.index('        case CMD_SET_RENDER_ENABLE:'):self.exec.index('        case CMD_REPORT_VALUE:')]
        self.assertLess(cond.index('if (mk8_cr_known(q))'), cond.index('mk8_cr_try(q, r->x[0])'))
        # (oq_chunk_stats.py may count the decision after it, inside the same block)
        self.assertRegex(cond, r'if \(mk8_cr_known\(q\)\) \{ mk8_cr_live = false; st\.render_off = r->x\[0\] == 0;( if \(mk8oq_on > 0\) mk8oq_cond\(q, 0\);)? \}')
        self.assertIn('*mk8_cr_seen_at(o->rep_out[k]) = (Mk8CrSeen){o->rep_out[k], base + sum, mk8_cr_resets};', self.exec)
        self.assertIn('} else { base = 0; sum = 0; mk8_cr_resets++; }', self.exec)
        body = self.exec[self.exec.index('static bool mk8_cr_known('):]
        self.assertIn('mk8_ck_state = mode ? strcmp(mode, "0") != 0 : (eight && *eight && strcmp(eight, "0") != 0);', body)
        self.assertLess(self.exec.index('static Mk8CrSeen mk8_cr_seen['), self.exec.index('static void mk8_oq_resolve(Mk8Oq *o)'))

    def test_reset_shape_by_default_and_others_opt_in(self):
        body = self.exec[self.exec.index('static bool mk8_cr_enabled(void)'):]
        self.assertIn('bool want = mk8_cr_all || (!mode && !recording);', body)
        self.assertIn('bool recording = mk8r_eligible(NULL);', body)
        self.assertIn('mk8_cr_all = mode && *mode && strcmp(mode, "0") != 0;', body)
        try_ = self.exec[self.exec.index('static bool mk8_cr_try('):self.exec.index('static bool mk8_cr_draw_begin(')]
        # The reset shape: ResetCounter right before the pending report, one query since, the other operand 0.
        shape = try_.index('if (kp > 0 && !o->rep_out[kp - 1] && o->rep_after[kp] == o->rep_after[kp - 1] + 1 && fin[0] == 0 && o->pool) {')
        self.assertIn('query = o->rep_after[kp - 1];', try_[shape:])
        self.assertIn('eligible = reset_shape = query < o->n;', try_[shape:])
        self.assertIn('const uint64_t *fin = sa >= 0 ? q + 2 : q;', try_)
        # The older shapes stay behind MK8_OCCL_GPU=1.
        self.assertLess(shape, try_.index('} else if (mk8_cr_all) {'))
        self.assertIn('} else if (mk8_cr_all && sa >= 0 && sa == sb && ka != kb) {', try_)
        # The reset clears the running total, so the report after it holds that query alone (as on the CPU path).
        self.assertIn('} else { base = 0; sum = 0; mk8_cr_resets++; }', self.exec)
        self.assertIn('ext[n_ext++] = VK_EXT_CONDITIONAL_RENDERING_EXTENSION_NAME;', self.device)
        # (24 entries or more: later patches, such as pipeline_library.py, may enlarge it again)
        size = re.search(r'const char \*ext\[(\d+)\];\n    uint32_t n_ext = 0;\n    ext\[n_ext\+\+\] = VK_KHR_SWAPCHAIN_EXTENSION_NAME;', self.device)
        self.assertGreaterEqual(int(size.group(1)), 24)

    @unittest.skipUnless(DEFAULT_COMPILER.is_file(), 'Native compiler required')
    def test_gpu_conditions_and_recording_across_races(self):
        folder = self.runtime/'nvn/vulkan'
        rec = (folder/'mk8_parallel_record.inc').read_text(encoding='utf-8')
        src, exe = folder/'eligible.c', folder/'eligible.exe'
        src.write_text('''
#include <stdbool.h>
#include <stdlib.h>
#include <string.h>
#define LOG(...) ((void)0)
#define vkGetDeviceProcAddr(dev, name) ((void *)&mk8_cond_render)
typedef void *PFN_vkCmdBeginConditionalRenderingEXT, *PFN_vkCmdEndConditionalRenderingEXT;
static void *mk8_cr_pbegin, *mk8_cr_pend;
static bool mk8_cr_all, mk8_cond_render;
static int mk8_cr_state = -1;
typedef struct { int seq; bool main_begun, upload_begun; } Sub;
static Sub subs[1];
static int cur_sub, submit_seq, mk8r_state = -1, drains, created, mk8r_workers, mk8r_seg_draws;
static bool mk8_cr_live;
#define MK8R_W 8
#define FATAL(...) abort()
#define pthread_t int
#define pthread_create(...) (++created, 0)
#define pthread_detach(...) ((void)0)
void mk8r_drain(void) { drains++; }
static bool mk8_cr_enabled(void);
''' + rec[rec.index('static int mk8r_flag('):rec.index('static Mk8rSeg *mk8r_open(')] +
            rec[rec.index('static void mk8r_after_present('):rec.index('// device.c backend_present:')] +
            self.exec[self.exec.index('static bool mk8_cr_enabled(void) {'):self.exec.index('static bool mk8_cr_slot_buffer(')] + '''
static int mode(void) {
    bool recording = mk8r_on();
    if (mk8_cr_enabled()) return recording ? -1 : (mk8_cr_all ? 2 : 1);
    return recording ? 3 : 0;
}
int main(int argc, char **argv) {
    mk8_cond_render = atoi(argv[1]);
    int menu = atoi(argv[2]), race = atoi(argv[3]);
    if (mode() != menu) return 1;
    for (int i = 0; i < 2; ++i) {
        mk8r_split_requested = mk8_cr_live = true;
        mk8r_after_present();
        if (mode() != menu) return 2;
        mk8_cr_live = false;
        subs[0] = (Sub){submit_seq + 1, true, false};
        mk8r_after_present();
        if (mode() != menu) return 3;
        submit_seq++;
        mk8r_after_present();
        if (mode() != race) return 4;
        mk8r_split_requested = false;
        mk8r_after_present();
        if (mode() != menu) return 5;
    }
    if (drains != (race == 3 && menu != 3 ? 2 : 0)) return 6;
    return created != (race == 3 ? 3 : 0);
}
''', encoding='utf-8')
        subprocess.run([*cflags(), src, '-o', exe], env=compiler_env(), check=True)
        clean = {k: v for k, v in os.environ.items() if not k.startswith('MK8_')}
        rec = dict(MK8_PARALLEL_RECORD='1')
        both = dict(rec, MK8_FSR4_CAPTURE='1')
        for flags, extension, menu, race in (
            ({}, 1, 1, 3), ({}, 0, 0, 3), (rec, 1, 3, 3), (both, 1, 1, 1), (both, 0, 0, 0),
            (dict(MK8_EIGHT_PLAYERS='1', MK8_DLSS_FG='1'), 1, 1, 1),
            (dict(MK8_EIGHT_PLAYERS='1'), 1, 3, 3), (dict(MK8_PARALLEL_RECORD='0'), 1, 1, 1),
            (dict(MK8_FSR4_CAPTURE='1'), 1, 1, 1), (dict(MK8_OCCL_GPU='1'), 1, 2, 2),
            (dict(both, MK8_OCCL_GPU='0'), 1, 0, 0), (dict(rec, MK8_OCCL_GPU='1'), 1, 2, 2),
        ):
            with self.subTest(flags=flags, extension=extension):
                subprocess.run([exe, str(extension), str(menu), str(race)], env=dict(clean, **flags), check=True)

    def test_prepare_refuses_twice(self):
        with self.assertRaises(ValueError):
            conditional_gpu.prepare(self.runtime)

    @unittest.skipUnless(CLANG and (TOOLS/'deps/linux/include').is_dir(), 'Clang and Linux SDK headers required')
    def test_prepared_executor_and_device_compile(self):
        flags = ['-fsyntax-only', '-std=gnu11', '-Werror=implicit-function-declaration', '-Wno-format', '-pthread',
                 '-D_FILE_OFFSET_BITS=64', '-DGAME_ID="mk8d"', '-DGAMELIB_ID="x"',
                 *('-I'+str(p) for p in (self.runtime, self.runtime/'nvn', self.runtime/'net',
                                         TOOLS/'deps/linux/include', TOOLS/'linux-sdk/include'))]
        for name in ('exec.c', 'device.c'):
            result = subprocess.run([CLANG, *flags, str(self.runtime/'nvn/vulkan'/name)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr[-4000:])


@unittest.skipUnless(CLANG and LAVAPIPE.is_file(), 'Clang and Mesa lavapipe required')
class LavapipeTests(unittest.TestCase):
    def test_query_predicate_modes_and_carry(self):
        with tempfile.TemporaryDirectory(dir=ROOT/'local' if (ROOT/'local').is_dir() else None) as folder:
            binary = Path(folder)/'conditional_gpu'
            build = subprocess.run([CLANG, '-std=gnu11', '-Wall', '-O1', str(ROOT/'tests/native_conditional_gpu.c'),
                                    '-o', str(binary), '-lvulkan'], capture_output=True, text=True)
            if build.returncode:
                self.skipTest('Vulkan loader/headers unavailable: ' + build.stderr[-400:])
            env = dict(os.environ, VK_ICD_FILENAMES=str(LAVAPIPE))
            result = subprocess.run([str(binary)], capture_output=True, text=True, env=env, timeout=120)
            if result.returncode == 77:
                self.skipTest('No device with conditional rendering')
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn('samples 4 0 pixels ffffffff 00000000 00000000 ffffffff', result.stdout)


if __name__ == '__main__':
    unittest.main()
