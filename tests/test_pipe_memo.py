"""Pipeline memo hits skip hash+lookup; attr loop runs active lanes only."""

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "toolchain"))
from host import prepare_host_sources
import pipe_memo


class PipeMemoTests(unittest.TestCase):
    def test_boundaries_are_checked(self):
        with tempfile.TemporaryDirectory() as folder:
            runtime = Path(folder) / "runtime"
            target = runtime / "nvn/vulkan/exec.c"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("int x;\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                pipe_memo.prepare(runtime)

    def test_full_chain_applies_once(self):
        with tempfile.TemporaryDirectory() as folder:
            runtime = prepare_host_sources(
                ROOT / "upstream/smm2recomp/recomp", Path(folder) / "host"
            )
            text = (runtime / "nvn/vulkan/exec.c").read_text(encoding="utf-8")
            self.assertIn("toolchain/pipe_memo.py", text)
            self.assertIn("mk8_pmem[mslot]", text)
            self.assertIn("memset(mk8_pmem, 0, sizeof mk8_pmem);", text)
            self.assertIn("__builtin_ctz(am)", text)
            self.assertIn("for (uint32_t am = pr->vi->attr_mask; am;)", text)
            # pipeline_key_cache (runs first) removed both direct hash_words(&k)
            # sites; pipe_key_cached supplies ph (its own hash uses `out`).
            self.assertEqual(
                text.count("hash_words(0xcbf29ce484222325ull, &k, sizeof k)"), 0
            )
            self.assertIn("pipe_key_cached(&st", text)
            self.assertIn("memo hit", text)
            # pslot must be function-scoped (store runs after the miss branch)
            self.assertIn("uint32_t pslot = 0;", text)
            pipe_memo.prepare(runtime)
            self.assertEqual(
                text,
                (runtime / "nvn/vulkan/exec.c").read_text(encoding="utf-8"),
            )


if __name__ == "__main__":
    unittest.main()
