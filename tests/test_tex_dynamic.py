"""Periodic sample-first plugs in (vk.h field + textures.c logic)."""

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "toolchain"))
from host import prepare_host_sources
import tex_dynamic


class TexDynamicTests(unittest.TestCase):
    def test_boundaries_are_checked(self):
        with tempfile.TemporaryDirectory() as folder:
            runtime = Path(folder) / "runtime"
            (runtime / "nvn/vulkan").mkdir(parents=True, exist_ok=True)
            (runtime / "nvn/vulkan/vk.h").write_text("int x;\n", encoding="utf-8")
            (runtime / "nvn/vulkan/textures.c").write_text("int x;\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                tex_dynamic.prepare(runtime)

    def test_full_chain_applies_once(self):
        with tempfile.TemporaryDirectory() as folder:
            runtime = prepare_host_sources(
                ROOT / "upstream/smm2recomp/recomp", Path(folder) / "host"
            )
            header = (runtime / "nvn/vulkan/vk.h").read_text(encoding="utf-8")
            self.assertIn("full_sample_frame", header)
            text = (runtime / "nvn/vulkan/textures.c").read_text(encoding="utf-8")
            self.assertIn("toolchain/tex_dynamic.py", text)
            self.assertIn("sample first", text)
            self.assertIn("absolute backstop", text)
            # restyle/new/dynamic still force the old full path
            self.assertIn("else if (!full && periodic)", text)
            self.assertIn("stable_checks > 8 ? 63 : 7", text)
            self.assertIn("re-prove stability after any full", text)
            exec_text = (runtime / "nvn/vulkan/exec.c").read_text(encoding="utf-8")
            self.assertIn("prof_up_new", exec_text)
            self.assertIn("new %llu per %llu re %llu skip %llu", exec_text)
            self.assertIn("upB", exec_text)
            tex_dynamic.prepare(runtime)
            after_h = (runtime / "nvn/vulkan/vk.h").read_text(encoding="utf-8")
            self.assertEqual(header, after_h)
            self.assertEqual(
                text,
                (runtime / "nvn/vulkan/textures.c").read_text(encoding="utf-8"),
            )


if __name__ == "__main__":
    unittest.main()
