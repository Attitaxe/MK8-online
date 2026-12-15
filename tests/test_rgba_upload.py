"""RGBA upload reuses the pending slot when it fits (movie path only)."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "toolchain"))
from host import prepare_host_sources
import rgba_upload
from native import DEFAULT_COMPILER, TARGET_FLAGS, cc, compiler_env


class RgbaUploadTests(unittest.TestCase):
    @unittest.skipUnless(DEFAULT_COMPILER.is_file(), "Native compiler required")
    def test_pending_frame_survives_failed_growth(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "frame.c"
            source.write_text("""
#include <stdint.h>
#include <stdbool.h>
#include <stdlib.h>
#include <string.h>
#include <assert.h>
#include <pthread.h>
typedef struct {
    void *pending_rgba;
    uint32_t pending_stride, pending_w, pending_h;
    bool gpu_owned;
} TexBackend;
typedef struct { TexBackend *backend; } NvnTexture;
static pthread_mutex_t pending_lock = PTHREAD_MUTEX_INITIALIZER;
static int allocations;
static void *grow(void *old, size_t n) {
    return ++allocations == 2 ? NULL : realloc(old, n);
}
#define realloc grow
""" + rgba_upload.NEW + """
int main(void) {
    TexBackend b = {0};
    NvnTexture t = {&b};
    renderer_upload_rgba(&t, "1234", 1, 1, 4);
    renderer_upload_rgba(&t, "abcd", 1, 1, 4);
    assert(allocations == 1);
    renderer_upload_rgba(&t, "abcdefgh", 2, 1, 8);
    assert(allocations == 2 && b.pending_w == 1 && !memcmp(b.pending_rgba, "abcd", 4));
    renderer_upload_rgba(&t, "abcdefgh", 2, 1, 8);
    assert(allocations == 3 && b.pending_w == 2 && !memcmp(b.pending_rgba, "abcdefgh", 8));
    free(b.pending_rgba);
}
""", encoding="utf-8")
            exe = source.with_suffix(".exe")
            subprocess.run([*cc(), *TARGET_FLAGS, "-pthread", "-UNDEBUG", str(source), "-o", str(exe)],
                           env=compiler_env(), check=True, timeout=120)
            subprocess.run([str(exe)], check=True, timeout=30)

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
