"""Full hashes keep their safety interval even when samples match."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "toolchain"))
from host import prepare_host_sources
import tex_dynamic
from native import DEFAULT_COMPILER, TARGET_FLAGS, cc, compiler_env


class TexDynamicTests(unittest.TestCase):
    @unittest.skipUnless(DEFAULT_COMPILER.is_file(), "Native compiler required")
    def test_unsampled_write_is_seen_by_periodic_check(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder)
            runtime = prepare_host_sources(ROOT / "upstream/smm2recomp/recomp", out / "host")
            text = (runtime / "nvn/vulkan/textures.c").read_text(encoding="utf-8")
            hashes = text[text.index("static uint64_t hash_full("):text.index("static pthread_mutex_t pending_lock")]
            start = text.index("    bool periodic = frame - b->full_frame")
            periodic = text[start:text.index("    if (!b->tp)", start)]
            source = out / "periodic.c"
            source.write_text("""
#include <assert.h>
#include <stdint.h>
#include <stdbool.h>
#include <string.h>
""" + hashes + """
static uint8_t mem[16384];
static uint64_t prof_up_skip, total = sizeof mem;
static struct { bool uploaded; uint64_t full_frame, data_hash, sample_hash; } state;
static void check(uint64_t frame, bool restyle) {
    typeof(state) *b = &state;
    bool full = !b->uploaded;
    uint64_t full_hash_budget = 4 << 20;
""" + periodic + """
    if (!full && !restyle && fnv_sample(mem, total) == b->sample_hash) return;
    uint64_t h = hash_full(mem, total);
    b->full_frame = frame;
""" + tex_dynamic.SAMPLE_NEW + """
    b->data_hash = h;
    b->uploaded = true;
}
int main(void) {
    check(0, false);
    check(120, false);
    assert(prof_up_skip == 1);
    mem[1] = 42;
    assert(fnv_sample(mem, total) == state.sample_hash);
    assert(hash_full(mem, total) != state.data_hash);
    check(240, false);
    assert(state.data_hash == hash_full(mem, total));
    check(360, true);
    assert(prof_up_skip == 1);
}
""", encoding="utf-8")
            exe = out / "periodic.exe"
            subprocess.run([*cc(), *TARGET_FLAGS, "-std=gnu11", "-UNDEBUG", str(source), "-o", str(exe)],
                           env=compiler_env(), check=True, timeout=120)
            subprocess.run([str(exe)], check=True, timeout=30)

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
            text = (runtime / "nvn/vulkan/textures.c").read_text(encoding="utf-8")
            self.assertIn("toolchain/tex_dynamic.py", text)
            self.assertIn("frame - b->full_frame >= 120", text)
            self.assertIn("if (!full && periodic) { full = true;", text)
            self.assertIn("if (b->uploaded && !b->dynamic && ((frame + ((uintptr_t)b >> 6)) & 7)) return;", text)
            self.assertIn("b->full_frame = frame;\n" + tex_dynamic.SAMPLE_NEW, text)
            exec_text = (runtime / "nvn/vulkan/exec.c").read_text(encoding="utf-8")
            self.assertIn("prof_up_new", exec_text)
            self.assertIn("new %llu per %llu re %llu skip %llu", exec_text)
            self.assertIn("upB", exec_text)
            tex_dynamic.prepare(runtime)
            self.assertEqual(
                text,
                (runtime / "nvn/vulkan/textures.c").read_text(encoding="utf-8"),
            )


if __name__ == "__main__":
    unittest.main()
