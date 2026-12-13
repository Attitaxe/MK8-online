"""Ahead shares the draw path's translation pack (no duplicate translate)."""

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "toolchain"))
from host import prepare_host_sources
import ahead_cached


class AheadCachedTests(unittest.TestCase):
    def test_boundaries_are_checked(self):
        with tempfile.TemporaryDirectory() as folder:
            runtime = Path(folder) / "runtime"
            target = runtime / "nvn/vulkan/ahead.c"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("int x;\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                ahead_cached.prepare(runtime)

    def test_full_chain_applies_once(self):
        with tempfile.TemporaryDirectory() as folder:
            runtime = prepare_host_sources(
                ROOT / "upstream/smm2recomp/recomp", Path(folder) / "host"
            )
            text = (runtime / "nvn/vulkan/ahead.c").read_text(encoding="utf-8")
            self.assertIn("toolchain/ahead_cached.py", text)
            self.assertIn("mk8_translate_cached(s->code[0]", text)
            self.assertIn("mk8_translate_cached(s->code[1]", text)
            self.assertIn("mk8_translate_cached(s->code[2]", text)
            self.assertNotIn("maxwell_translate(s->code[", text)
            ahead_cached.prepare(runtime)
            self.assertEqual(
                text,
                (runtime / "nvn/vulkan/ahead.c").read_text(encoding="utf-8"),
            )


if __name__ == "__main__":
    unittest.main()
