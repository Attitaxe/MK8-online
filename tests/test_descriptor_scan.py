"""Descriptor binding lists are precomputed; draws iterate lists, not scans."""

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "toolchain"))
from host import prepare_host_sources
import descriptor_scan


class DescriptorScanTests(unittest.TestCase):
    def test_boundaries_are_checked(self):
        with tempfile.TemporaryDirectory() as folder:
            runtime = Path(folder) / "runtime"
            target = runtime / "nvn/vulkan/exec.c"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("int x;\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                descriptor_scan.prepare(runtime)

    def test_full_chain_applies_once(self):
        with tempfile.TemporaryDirectory() as folder:
            runtime = prepare_host_sources(
                ROOT / "upstream/smm2recomp/recomp", Path(folder) / "host"
            )
            text = (runtime / "nvn/vulkan/exec.c").read_text(encoding="utf-8")
            self.assertIn("toolchain/descriptor_scan.py", text)
            self.assertIn("mk8_scan_build", text)
            self.assertIn("scan_idx[sset][j]", text)
            self.assertIn("scan2_idx[sset][j]", text)
            self.assertIn("scan_n2[sset]", text)
            # old double scans are gone from stage_set (loop bounds use lists)
            self.assertNotIn("for (int i = 0; i < p->nbinds; i++)", text)
            descriptor_scan.prepare(runtime)
            self.assertEqual(
                text,
                (runtime / "nvn/vulkan/exec.c").read_text(encoding="utf-8"),
            )


if __name__ == "__main__":
    unittest.main()
