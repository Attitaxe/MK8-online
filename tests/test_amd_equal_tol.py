"""Tests for toolchain/amd_equal_tol.py: default depth EQUAL tolerance on AMD GPUs."""
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'toolchain'))
import amd_equal_tol
import env_cache


HARNESS = r'''
#include <assert.h>
#include <stdint.h>
#include <stddef.h>

{helper}

int main(void) {{
    // Unset env: enabled on AMD (0x1002), disabled on NVIDIA / Intel / others.
    assert(mk8_use_equal_tol(NULL, 0x1002) == 1);
    assert(mk8_use_equal_tol(NULL, 0x10de) == 0);
    assert(mk8_use_equal_tol(NULL, 0x8086) == 0);
    assert(mk8_use_equal_tol(NULL, 0x0000) == 0);

    // Explicit "0" disables on every GPU including AMD.
    assert(mk8_use_equal_tol("0", 0x1002) == 0);
    assert(mk8_use_equal_tol("0", 0x10de) == 0);

    // Explicit "1" or legacy non-NULL values enable on every GPU.
    assert(mk8_use_equal_tol("1", 0x1002) == 1);
    assert(mk8_use_equal_tol("1", 0x10de) == 1);
    assert(mk8_use_equal_tol("1", 0x8086) == 1);
    assert(mk8_use_equal_tol("", 0x10de) == 1);
    assert(mk8_use_equal_tol("yes", 0x8086) == 1);
    return 0;
}}
'''


class AmdEqualTolTest(unittest.TestCase):
    def _make_runtime(self, tmp):
        runtime = Path(tmp)/'runtime'
        exec_c = runtime/'nvn/vulkan/exec.c'
        exec_c.parent.mkdir(parents=True)
        exec_c.write_text(
            'static void draw_(CmdRec *r, bool indexed) {\n'
            '    VkCompareOp dop = VK_COMPARE_OP_EQUAL;\n'
            '    static int tol = -1;\n'
            '    if (tol < 0) tol = getenv("LARECOMP_VK_EQUAL_TOL") != NULL;\n'
            '    bool equal_tol = dop == VK_COMPARE_OP_EQUAL && tol;\n'
            '    if (equal_tol) dop = VK_COMPARE_OP_LESS_OR_EQUAL;\n'
            '}\n',
            encoding='utf-8',
        )
        return runtime, exec_c

    def test_prepare_rewrites_and_survives_env_cache(self):
        with tempfile.TemporaryDirectory() as tmp:
            runtime, exec_c = self._make_runtime(tmp)
            amd_equal_tol.prepare(runtime)
            prepared = exec_c.read_text(encoding='utf-8')
            self.assertIn('mk8_use_equal_tol', prepared)
            self.assertIn('g_vk.props.vendorID', prepared)
            self.assertNotIn('getenv("LARECOMP_VK_EQUAL_TOL") != NULL', prepared)

            # Applying twice must fail loudly rather than duplicating the helper.
            with self.assertRaises(ValueError):
                amd_equal_tol.prepare(runtime)

            # env_cache must cache the getenv call cleanly.
            count = env_cache.prepare(runtime)
            self.assertEqual(count, 1)
            cached = exec_c.read_text(encoding='utf-8')
            self.assertIn('mk8_env_value_ = getenv("LARECOMP_VK_EQUAL_TOL")', cached)

    def test_compiled_helper_behavior(self):
        cc = shutil.which('cc') or shutil.which('clang') or shutil.which('gcc')
        if not cc:
            self.skipTest('no C compiler on PATH')
        with tempfile.TemporaryDirectory() as tmp:
            runtime, exec_c = self._make_runtime(tmp)
            amd_equal_tol.prepare(runtime)
            prepared = exec_c.read_text(encoding='utf-8')
            match = re.search(r'static inline int mk8_use_equal_tol\(.*?\n\}', prepared, re.S)
            self.assertIsNotNone(match)
            src = Path(tmp)/'test_equal_tol.c'
            exe = Path(tmp)/'test_equal_tol'
            src.write_text(HARNESS.format(helper=match.group(0)), encoding='utf-8')
            subprocess.run([cc, '-Wall', '-Wextra', '-Werror', str(src), '-o', str(exe)], check=True)
            subprocess.run([str(exe)], check=True)


if __name__ == '__main__':
    unittest.main()
