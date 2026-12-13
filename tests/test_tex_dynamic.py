"""Periodic sample-first plugs in (vk.h field + textures.c logic)."""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "toolchain"))
from host import prepare_host_sources
from native import DEFAULT_COMPILER
import tex_dynamic

# The periodic check of one texture whose sampled bytes never change, as upload_texture runs it: the prepared
# sample-first block, then the full-hash bookkeeping (CAUSE_COUNT_NEW and the full path's b->full_frame).
BACKSTOP = r"""#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
typedef struct { uint64_t sample_hash, full_frame, full_sample_frame; uint32_t stable_checks; int tp, tp_gen; bool uploaded; } TexBackend;
static uint64_t full_hash_budget, prof_up_skip;
static uint64_t fnv_sample(const void *mem, uint64_t total) { (void)mem; (void)total; return 7; }
static int texpatch_identify(void *t) { (void)t; return -1; }
static int texpatch_generation(void) { return 0; }
int main(void) {
    TexBackend tb = {.sample_hash = 7, .uploaded = true}, *b = &tb;
    void *t = 0, *mem = 0;
    uint64_t total = 4096, fulls = 0, last = 0, gap = 0;
    for (uint64_t frame = 8; frame <= 6000; frame += 8) {  /* (a non-dynamic texture is checked every 8th frame) */
        full_hash_budget = 4 << 20;
        bool full = false;
/*PERIODIC*/
        if (full) {
            fulls++;
            if (frame - last > gap) gap = frame - last;
            last = frame;
            b->full_frame = frame;
            b->full_sample_frame = frame;
        }
    }
    printf("%llu %llu\n", (unsigned long long)fulls, (unsigned long long)gap);
    return 0;
}
"""


class TexDynamicTests(unittest.TestCase):
    def test_boundaries_are_checked(self):
        with tempfile.TemporaryDirectory() as folder:
            runtime = Path(folder) / "runtime"
            (runtime / "nvn/vulkan").mkdir(parents=True, exist_ok=True)
            (runtime / "nvn/vulkan/vk.h").write_text("int x;\n", encoding="utf-8")
            (runtime / "nvn/vulkan/textures.c").write_text("int x;\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                tex_dynamic.prepare(runtime)

    @unittest.skipUnless(DEFAULT_COMPILER.is_file(), "Native compiler required")
    def test_unchanged_samples_still_get_a_full_hash_every_600_frames(self):
        # The backstop catches changes the sample misses (a glyph atlas gaining glyphs) where page write tracking
        # is unavailable; a sample match must not postpone it.
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder)
            block = tex_dynamic.PERIODIC_NEW.replace(
                "    if (!b->tp) b->tp = texpatch_identify(t) + 1;", "    if (!b->tp) b->tp = texpatch_identify(t) + 1; (void)t;")
            source = out / "backstop.c"
            source.write_text(BACKSTOP.replace("/*PERIODIC*/", block), encoding="utf-8")
            exe = out / "backstop.exe"
            env = dict(os.environ, ZIG_GLOBAL_CACHE_DIR=str(ROOT / "local/native-tools/cache"))
            subprocess.run([str(DEFAULT_COMPILER), "cc", "-O1", str(source), "-o", str(exe)],
                           check=True, capture_output=True, env=env)
            fulls, gap = map(int, subprocess.run([str(exe)], check=True, capture_output=True, text=True).stdout.split())
        self.assertLessEqual(gap, 600 + 120)  # (the backstop is checked at the next periodic pass)
        self.assertGreaterEqual(fulls, 6000 // 720)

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
