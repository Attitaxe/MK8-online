"""Program lookup memo hits skip key hashing and the table walk."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "toolchain"))
from host import prepare_host_sources
import prog_memo
from native import DEFAULT_COMPILER, TARGET_FLAGS, cc, compiler_env


class ProgMemoTests(unittest.TestCase):
    @unittest.skipUnless(DEFAULT_COMPILER.is_file(), "Native compiler required")
    def test_reused_program_checks_live_stage_addresses(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "memo.c"
            exe = source.with_suffix(".exe")
            source.write_text("""
#include <stdint.h>
#include <stdbool.h>
#include <string.h>
#include <assert.h>
typedef struct { uint64_t code[3]; } Prog;
typedef struct { int stage_mask; struct { uint64_t code_addr; } stages[3]; } NvnProgram;
typedef int ShaderKey;
static struct { bool geometry; } g_vk = {true};
""" + prog_memo.TAB_NEW + """
static Prog *lookup(NvnProgram *np, ShaderKey *vkey, ShaderKey *fkey) {
""" + prog_memo.CHECK_NEW + """
    return NULL;
}
int main(void) {
    NvnProgram np = {3, {{1}, {2}, {3}}};
    Prog p = {{1, 2, 0}};
    ShaderKey key = 0;
    unsigned slot = ((uintptr_t)&np >> 4) & (MK8_PGM_N - 1);
    mk8_pgmem[slot].np = &np;
    mk8_pgmem[slot].pr = &p;
    assert(lookup(&np, &key, &key) == &p);
    for (int i = 0; i < 2; i++) {
        np.stages[i].code_addr++;
        assert(!lookup(&np, &key, &key));
        np.stages[i].code_addr--;
    }
    np.stage_mask = 7;
    assert(!lookup(&np, &key, &key));
    p.code[2] = 3;
    assert(lookup(&np, &key, &key) == &p);
    np.stages[2].code_addr++;
    assert(!lookup(&np, &key, &key));
    np.stage_mask = 3;
    assert(!lookup(&np, &key, &key));
}
""", encoding="utf-8")
            subprocess.run([*cc(), *TARGET_FLAGS, "-UNDEBUG", str(source), "-o", str(exe)],
                           env=compiler_env(), check=True, timeout=120)
            subprocess.run([str(exe)], check=True, timeout=30)

    def test_boundaries_are_checked(self):
        with tempfile.TemporaryDirectory() as folder:
            runtime = Path(folder) / "runtime"
            target = runtime / "nvn/vulkan/exec.c"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("int x;\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                prog_memo.prepare(runtime)

    def test_full_chain_applies_once(self):
        with tempfile.TemporaryDirectory() as folder:
            runtime = prepare_host_sources(
                ROOT / "upstream/smm2recomp/recomp", Path(folder) / "host"
            )
            text = (runtime / "nvn/vulkan/exec.c").read_text(encoding="utf-8")
            self.assertIn("toolchain/prog_memo.py", text)
            self.assertIn("mk8_pgmem[mslot]", text)
            self.assertIn("memset(mk8_pgmem, 0, sizeof mk8_pgmem);", text)
            self.assertIn("memo hit", text)
            self.assertIn("fill on miss", text)
            prog_memo.prepare(runtime)
            self.assertEqual(
                text,
                (runtime / "nvn/vulkan/exec.c").read_text(encoding="utf-8"),
            )


if __name__ == "__main__":
    unittest.main()
