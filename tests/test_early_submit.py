"""A pass start submits the draws recorded so far once MK8_SUBMIT_DRAWS are pending (opt-in; unset is off)."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'toolchain'))
from host import DEPS, prepare_host_sources
from native import DEFAULT_COMPILER
import early_submit


def prepared_exec():
    folder = tempfile.TemporaryDirectory()
    runtime = prepare_host_sources(ROOT/'upstream/smm2recomp/recomp', Path(folder.name))
    return folder, runtime, (runtime/'nvn/vulkan/exec.c').read_text(encoding='utf-8')


def between(text, start, end):
    i = text.index(start)
    return text[i:text.index(end, i)]


FIXTURE = '''#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#define LOG(...) printf(__VA_ARGS__)
static uint64_t cum_draws, mk8_es_draws;
static int submits;
static void renderer_submit(void) { submits++; mk8_es_draws = cum_draws; }  // (as vk_submit_extra records it)
static void pass_start(void) {
'''

CHECKS = '''
}
int main(int argc, char **argv) {
    int expect = atoi(argv[1]);  // the threshold this run is given (0: never)
    for (int draw = 1; draw <= 1000; draw++) {
        cum_draws++;
        if (draw % 10 == 0) pass_start();  // (a pass every 10 draws)
    }
    int want = expect ? 1000 / (((expect + 9) / 10) * 10) : 0;
    if (submits != want) { printf("submits %d, want %d\\n", submits, want); return 1; }
    return 0;
}
'''


class EarlySubmitTests(unittest.TestCase):
    def test_pass_start_submits_and_submission_resets_the_count(self):
        folder, runtime, text = prepared_exec()
        with folder:
            begin = between(text, 'static void begin_pass(void) {', 'g_pass_last_prog = NULL;')
            check = begin.index('if (every && cum_draws - mk8_es_draws >= (uint64_t)every) renderer_submit();')
            # (after the open pass has ended, before the next pass records into a command buffer)
            self.assertLess(begin.index('vk_end_pass();'), check)
            self.assertLess(check, begin.index('VkCommandBuffer cb = vk_cmd();'))
            submit = between(text, 'void vk_submit_extra(', 'void renderer_submit(void)')
            self.assertLess(submit.index('vkQueueSubmit2('), submit.index('mk8_es_draws = cum_draws;'))
            early_submit.prepare(runtime)
            self.assertEqual((runtime/'nvn/vulkan/exec.c').read_text(encoding='utf-8'), text)

    def test_boundaries_are_checked_before_writing(self):
        with tempfile.TemporaryDirectory() as folder:
            runtime = Path(folder)
            (runtime/'nvn/vulkan').mkdir(parents=True)
            original = early_submit.COUNTERS_OLD + '\n' + early_submit.PASS_OLD
            (runtime/'nvn/vulkan/exec.c').write_text(original, encoding='utf-8')
            with self.assertRaises(ValueError):
                early_submit.prepare(runtime)
            self.assertEqual((runtime/'nvn/vulkan/exec.c').read_text(encoding='utf-8'), original)


@unittest.skipUnless(DEFAULT_COMPILER.is_file(), 'Native compiler required')
class EarlySubmitNativeTests(unittest.TestCase):
    def test_threshold_from_the_environment(self):
        folder, runtime, text = prepared_exec()
        with folder:
            out = Path(folder.name)
            block = between(text, '    {   // MK8 (toolchain/early_submit.py)', '    st.rt_dirty = false;')
            source = out/'es.c'
            source.write_text(FIXTURE + block + CHECKS, encoding='utf-8')
            exe = out/'es.exe'
            env = dict(os.environ, ZIG_GLOBAL_CACHE_DIR=str(ROOT/'local/native-tools/cache'))
            build = subprocess.run([str(DEFAULT_COMPILER), 'cc', '-target', 'x86_64-windows-gnu', '-O2', '-I'+str(DEPS/'include'),
                                    str(source), '-o', str(exe)], env=env, capture_output=True, text=True)
            self.assertEqual(build.returncode, 0, build.stderr[-3000:])
            clean = {k: v for k, v in os.environ.items() if k != 'MK8_SUBMIT_DRAWS'}
            for value, expect in [(None, 0), ('100', 100), ('50', 50), ('0', 0), ('-3', 0), ('35', 35)]:
                run_env = dict(clean, **({'MK8_SUBMIT_DRAWS': value} if value is not None else {}))
                run = subprocess.run([str(exe), str(expect)], env=run_env, capture_output=True, text=True, timeout=30)
                self.assertEqual(run.returncode, 0, f'MK8_SUBMIT_DRAWS={value}: {run.stdout}')


if __name__ == '__main__':
    unittest.main()
