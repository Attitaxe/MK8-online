"""LARECOMP_GPUPROF_AT rows end at each submission, so GPU idle is not counted as a pass's work."""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'toolchain'))
from host import prepare_host_sources
import gpuprof_idle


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
            gpuprof_idle.prepare(runtime)
            self.assertEqual(path.read_text(encoding='utf-8'), text)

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
