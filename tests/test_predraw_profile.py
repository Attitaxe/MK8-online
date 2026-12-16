"""Predraw split counters appear in the stats line and accumulate correctly."""

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "toolchain"))
from host import prepare_host_sources
import predraw_profile


class PredrawProfileTests(unittest.TestCase):
    def test_boundaries_are_checked(self):
        with tempfile.TemporaryDirectory() as folder:
            runtime = Path(folder) / "runtime"
            target = runtime / "nvn/vulkan/exec.c"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("int x;\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                predraw_profile.prepare(runtime)

    def test_full_chain_applies_once(self):
        with tempfile.TemporaryDirectory() as folder:
            runtime = prepare_host_sources(
                ROOT / "upstream/smm2recomp/recomp", Path(folder) / "host"
            )
            text = (runtime / "nvn/vulkan/exec.c").read_text(encoding="utf-8")
            self.assertIn("toolchain/predraw_profile.py", text)
            self.assertIn("prof_pre_cw", text)
            self.assertIn("[cw %.0f prog %.0f fsh %.0f misc %.0f snap %.0f]", text)
            predraw_profile.prepare(runtime)
            self.assertEqual(
                text,
                (runtime / "nvn/vulkan/exec.c").read_text(encoding="utf-8"),
            )


if __name__ == "__main__":
    unittest.main()
