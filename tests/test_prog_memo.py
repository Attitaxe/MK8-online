"""Program lookup memo hits skip key hashing and the table walk."""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "toolchain"))
from host import prepare_host_sources
import prog_memo


# A get_program with the anchors prog_memo patches (prog_tab after shader_storage.py, as in exec.c).
MINI_EXEC = r"""#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef struct { uint64_t code_addr; uint32_t const_offset; } NvnShaderStage;
typedef struct NvnProgram { NvnShaderStage stages[6]; uint32_t stage_mask; void *backend; } NvnProgram;
typedef struct { uint8_t rt_kind[8]; uint32_t flip_x; } ShaderKey;
typedef struct { uint64_t code[3]; } Prog;
static struct { int geometry; } g_vk;
static struct { uint64_t key; Prog *prog; } *prog_tab;
static uint32_t prog_tab_capacity, prog_tab_count;
static int creates;
static void reset(void) {
    prog_tab_count = 0;
}
static uint32_t mk8_prog_tab_slot(uint64_t h) {
    uint32_t slot = (uint32_t)(h ^ (h >> 31)) & (prog_tab_capacity - 1);
    while (prog_tab[slot].key && prog_tab[slot].key != h) slot = (slot + 1) & (prog_tab_capacity - 1);
    return slot;
}
static Prog *get_program(NvnProgram *np, ShaderKey *vkey, ShaderKey *fkey) {
    bool gs = (np->stage_mask & 4) && np->stages[2].code_addr && g_vk.geometry;
    uint64_t h = 0xcbf29ce484222325ull;
    for (int i = 0; i < (gs ? 3 : 2); i++) { uint64_t a = np->stages[i].code_addr; for (int k = 0; k < 8; k++) { h ^= (a >> (k * 8)) & 0xFF; h *= 0x100000001B3ull; } }
    const uint8_t *vb = (const uint8_t *)vkey;
    for (size_t i = 0; i < sizeof *vkey; i++) { h ^= vb[i]; h *= 0x100000001B3ull; }
    if (!h) h = 1;
    uint32_t slot = mk8_prog_tab_slot(h);
    if (prog_tab[slot].key) return prog_tab[slot].prog;
    Prog *p = calloc(1, sizeof *p);
    creates++;
    prog_tab_count++;
    prog_tab[slot].key = h;
    prog_tab[slot].prog = p;
    for (int i = 0; i < (gs ? 3 : 2); i++) {
        p->code[i] = np->stages[i].code_addr;
    }
    return p;
}
int main(void) {
    prog_tab_capacity = 256;
    prog_tab = calloc(prog_tab_capacity, sizeof *prog_tab);
    NvnProgram np = {0};
    ShaderKey vk = {0}, fk = {0};
    np.stage_mask = 3;
    np.stages[0].code_addr = 0x1000;
    np.stages[1].code_addr = 0x2000;
    Prog *a = get_program(&np, &vk, &fk), *a2 = get_program(&np, &vk, &fk);
    np.stages[1].code_addr = 0x3000;  /* nvnProgramSetShaders on the same object */
    Prog *b = get_program(&np, &vk, &fk);
    np.stages[1].code_addr = 0x2000;
    Prog *a3 = get_program(&np, &vk, &fk);
    reset();
    printf("%d %d %d %d %llx\n", creates, a == a2, a != b, a == a3, (unsigned long long)b->code[1]);
    return 0;
}
"""


def compiler():
    tools = Path(os.environ.get("MK8_NATIVE_TOOLS", ROOT / "local/native-tools")) / "zig-x86_64-windows-0.17.0/zig.exe"
    if os.name == "nt" and tools.is_file():
        return [str(tools), "cc"]
    found = shutil.which("cc") or shutil.which("clang")
    return [found] if found else None


class ProgMemoTests(unittest.TestCase):
    def test_same_program_object_with_new_shaders_misses(self):
        command = compiler()
        if not command:
            self.skipTest("Requires a C compiler")
        with tempfile.TemporaryDirectory() as folder:
            runtime = Path(folder) / "runtime"
            source = runtime / "nvn/vulkan/exec.c"
            source.parent.mkdir(parents=True)
            source.write_text(MINI_EXEC, encoding="utf-8")
            prog_memo.prepare(runtime)
            self.assertIn("memo hit", source.read_text(encoding="utf-8"))
            exe = Path(folder) / ("memo.exe" if os.name == "nt" else "memo")
            subprocess.run([*command, "-O2", str(source), "-o", str(exe)], check=True, capture_output=True)
            out = subprocess.run([str(exe)], check=True, capture_output=True, text=True).stdout.split()
        # Two programs built; the repeat hits; new shaders on the same object give the other program,
        # and switching back finds the first one again.
        self.assertEqual(out, ["2", "1", "1", "1", "3000"])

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
