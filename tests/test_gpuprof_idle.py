"""LARECOMP_GPUPROF_AT rows end at each submission, so GPU idle is not counted as a pass's work."""
import sys
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'toolchain'))
from host import prepare_host_sources
import gpuprof_idle
from native import DEFAULT_COMPILER, TARGET_FLAGS, cc, compiler_env


class GpuprofIdleTests(unittest.TestCase):
    def test_submission_end_is_marked_and_idle_reported(self):
        with tempfile.TemporaryDirectory() as folder:
            runtime = prepare_host_sources(ROOT/'upstream/smm2recomp/recomp', Path(folder))
            path = runtime/'nvn/vulkan/exec.c'
            text = path.read_text(encoding='utf-8')
            submit = text[text.index('void vk_submit_extra('):]
            submit = submit[:submit.index('VK_CHECK(vkEndCommandBuffer(s->main));')]
            # (the mark is the main buffer's last command, after vk_cmd() and the upload buffer)
            self.assertIn('gp_mark(s->main, "(idle: submission end until the next one starts)");', submit)
            self.assertIn('if (!strncmp(gp_label[i], "(idle:", 6)) idle += (t[i + 1] - t[i]) * per;', text)
            self.assertIn('gp_dropped ? " [incomplete]" : ""', text)
            self.assertIn('gp_n = 0;\n    gp_dropped = 0;', text)
            self.assertIn('if (g_gpuprof_frame && gp_n && !gp_dropped)', text)
            self.assertIn(f'MK8_PASS_LINES = {len(text.splitlines()) + 1}', text)
            gpuprof_idle.prepare(runtime)
            self.assertEqual(path.read_text(encoding='utf-8'), text)

    @unittest.skipUnless(DEFAULT_COMPILER.is_file(), 'Native compiler required')
    def test_late_pass_lines_and_truncated_trace(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder)
            runtime = prepare_host_sources(ROOT/'upstream/smm2recomp/recomp', out/'host')
            text = (runtime/'nvn/vulkan/exec.c').read_text(encoding='utf-8')
            start = text.index('enum { MK8_PASS_LINES')
            counters = text[start:text.index('\n', text.index('static uint32_t prof_end_line', start))]
            start = text.index('        for (int l = 0; l < MK8_PASS_LINES;')
            report = text[start:text.index('\n', text.index('        memset(prof_end_line', start))]
            src, exe = out/'profile.c', out/'profile.exe'
            src.write_text('''
#include <assert.h>
#include <stdint.h>
#include <string.h>
#include <stdio.h>
''' + counters + '''
static int prof, g_gpuprof_frame, gp_n, gp_dropped;
static void end(int line) {
''' + gpuprof_idle.PASS_COUNT + '''
}
static void mark(void) {
''' + gpuprof_idle.MARK_LIMIT + '''
    ++gp_n;
}
int main(void) {
    char stats_text[96] = "";
    size_t n;
    end(7290);
    mark();
    assert(gp_n == 0 && prof_end_line[7290] == 0);
    prof = g_gpuprof_frame = 1;
    for (int i = 0; i < 21; ++i) end(7290);
    end(-1);
    end(MK8_PASS_LINES);
''' + report + '''
    assert(!strcmp(stats_text, " 7290:21 overflow:2") && !prof_end_line[7290] && !prof_end_line[MK8_PASS_LINES]);
    for (int i = 0; i < 511; ++i) mark();
    assert(gp_n == 511 && gp_dropped == 0);
    mark();
    assert(gp_n == 511 && gp_dropped == 1);
}
''', encoding='utf-8')
            subprocess.run([*cc(), *TARGET_FLAGS, '-UNDEBUG', src, '-o', exe], env=compiler_env(), check=True)
            subprocess.run([exe], check=True, timeout=10)

    def test_boundaries_are_checked_before_writing(self):
        with tempfile.TemporaryDirectory() as folder:
            runtime = Path(folder)
            (runtime/'nvn/vulkan').mkdir(parents=True)
            (runtime/'nvn/vulkan/exec.c').write_text(gpuprof_idle.END_OLD, encoding='utf-8')
            with self.assertRaises(ValueError):
                gpuprof_idle.prepare(runtime)
            self.assertEqual((runtime/'nvn/vulkan/exec.c').read_text(encoding='utf-8'), gpuprof_idle.END_OLD)


if __name__ == '__main__':
    unittest.main()
