"""RGBA upload reuses the pending slot when it fits (movie path only)."""

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "toolchain"))
from host import prepare_host_sources
import rgba_upload


class RgbaUploadTests(unittest.TestCase):
    def test_boundaries_are_checked(self):
        with tempfile.TemporaryDirectory() as folder:
            runtime = Path(folder) / "runtime"
            target = runtime / "nvn/vulkan/textures.c"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("int x;\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                rgba_upload.prepare(runtime)

    def test_full_chain_applies_once(self):
        with tempfile.TemporaryDirectory() as folder:
            runtime = prepare_host_sources(
                ROOT / "upstream/smm2recomp/recomp", Path(folder) / "host"
            )
            text = (runtime / "nvn/vulkan/textures.c").read_text(encoding="utf-8")
            self.assertIn("toolchain/rgba_upload.py", text)
            self.assertIn("reuse the pending slot when it fits", text)
            # idempotent: second prepare is a no-op
            rgba_upload.prepare(runtime)
            self.assertEqual(
                text,
                (runtime / "nvn/vulkan/textures.c").read_text(encoding="utf-8"),
            )


if __name__ == "__main__":
    unittest.main()
