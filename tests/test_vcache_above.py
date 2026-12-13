"""Above-cap staging import: shape + full-chain composition (no compiler needed)."""

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "toolchain"))
from host import prepare_host_sources


class VcacheAboveTests(unittest.TestCase):
    def test_boundaries_are_checked(self):
        with tempfile.TemporaryDirectory() as folder:
            runtime = Path(folder) / "runtime"
            target = runtime / "nvn/vulkan/exec.c"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("int x;\n", encoding="utf-8")
            import vcache_above

            with self.assertRaises(ValueError):
                vcache_above.prepare(runtime)

    def test_staging_composes_with_full_chain(self):
        with tempfile.TemporaryDirectory() as folder:
            runtime = prepare_host_sources(
                ROOT / "upstream/smm2recomp/recomp", Path(folder) / "host"
            )
            text = (runtime / "nvn/vulkan/exec.c").read_text(encoding="utf-8")
            self.assertIn("mk8_stage_ensure", text)
            self.assertIn("mk8_stage_span(e->lo, e->hi)", text)
            self.assertIn("mk8_stage_reset();", text)
            # transient copy survives as the import-failure fallback
            self.assertIn("vk_transient_copy", text)
            import vcache_above

            vcache_above.prepare(runtime)
            self.assertEqual(
                text,
                (runtime / "nvn/vulkan/exec.c").read_text(encoding="utf-8"),
            )


if __name__ == "__main__":
    unittest.main()
