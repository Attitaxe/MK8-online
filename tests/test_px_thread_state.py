"""Per-thread chunk state and guarded shared state are applied once; seed/capture cover the carried values."""
from pathlib import Path
import re
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'toolchain'))
import px_thread_state

UPSTREAM = ROOT/'upstream/smm2recomp/recomp'


@unittest.skipUnless((UPSTREAM/'runtime/nvn/vulkan/exec.c').is_file(), 'Upstream sources required')
class PxThreadStateTests(unittest.TestCase):
    def test_applied(self):
        from host import prepare_host_sources
        with tempfile.TemporaryDirectory() as folder:
            runtime = prepare_host_sources(UPSTREAM, Path(folder))
            text = (runtime/'nvn/vulkan/exec.c').read_text(encoding='utf-8')
            for _, new in px_thread_state.TLS + px_thread_state.SHARED:
                self.assertEqual(text.count(new), 1, new[:80])
            # draw_'s wide_frame is the seeded per-thread one, and only that
            self.assertNotIn('static uint64_t wide_frame', text)
            code = '\n'.join(line.split('//')[0] for line in text.splitlines())  # (comments may name it)
            self.assertEqual(len(re.findall(r'(?<![\w.>])wide_frame\s*==?', code)), 0)  # (no use of the old static)
            self.assertGreaterEqual(text.count('mk8px_wide_frame'), 5)
            # everything seeded is captured, and the seed runs before the list does (defined ahead of exec_list)
            seed = text[text.index('void mk8px_tls_seed(void) {'):]
            seed = seed[:seed.index('\n}\n')]
            for name in ('mk8_blur_sequence', 'g_mirror_w', 'pass_sx', 'vp_oy', 'mk8px_wide_frame', 'snap_ok', 'naliases', 'in_pass'):
                self.assertIn(name, seed)
            self.assertLess(text.index('void mk8px_tls_seed(void) {'), text.index('static void exec_list(uint64_t handle, int depth) {'))
            before = text
            px_thread_state.prepare(runtime)
            self.assertEqual(before, (runtime/'nvn/vulkan/exec.c').read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
