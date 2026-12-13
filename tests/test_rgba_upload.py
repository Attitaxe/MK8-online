"""RGBA upload reuses the pending slot when it fits (movie path only)."""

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
import rgba_upload


HARNESS = r"""#include <pthread.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef struct { void *pending_rgba; uint32_t pending_w, pending_h, pending_stride; bool gpu_owned; } TexBackend;
typedef struct { TexBackend *backend; } NvnTexture;
static int locked, mallocs, copies_locked;
static void *counted_malloc(size_t n) { mallocs++; return malloc(n); }
static void *checked_memcpy(void *d, const void *s, size_t n) { if (locked) copies_locked++; return memcpy(d, s, n); }
static int lock_(pthread_mutex_t *m) { locked++; return pthread_mutex_lock(m); }
static int unlock_(pthread_mutex_t *m) { locked--; return pthread_mutex_unlock(m); }
static pthread_mutex_t pending_lock = PTHREAD_MUTEX_INITIALIZER;
#define malloc counted_malloc
#define memcpy checked_memcpy
#define pthread_mutex_lock lock_
#define pthread_mutex_unlock unlock_
/*FUNCTION*/
#undef malloc
#undef memcpy
#undef pthread_mutex_lock
#undef pthread_mutex_unlock
static void *take(TexBackend *b) { void *px = b->pending_rgba; b->pending_rgba = NULL; return px; }  /* upload_pending */
int main(void) {
    TexBackend b = {0}; NvnTexture t = {&b};
    unsigned char a[64], c[64], d[128];
    memset(a, 1, sizeof a); memset(c, 2, sizeof c); memset(d, 3, sizeof d);
    renderer_upload_rgba(&t, a, 4, 4, 16);           /* first frame: a new buffer */
    void *first = b.pending_rgba;
    renderer_upload_rgba(&t, c, 4, 4, 16);           /* not taken yet, same size: reused */
    int reused = b.pending_rgba == first && ((unsigned char *)b.pending_rgba)[63] == 2;
    renderer_upload_rgba(&t, d, 4, 8, 16);           /* larger: a new buffer with the new contents */
    int grown = b.pending_h == 8 && ((unsigned char *)b.pending_rgba)[127] == 3;
    free(take(&b));                                  /* the renderer took it */
    renderer_upload_rgba(&t, a, 4, 4, 16);           /* nothing pending: a new buffer */
    printf("%d %d %d %d %d %d\n", mallocs, reused, grown, copies_locked, locked, b.gpu_owned);
    free(take(&b));
    return 0;
}
"""


def compiler():
    tools = Path(os.environ.get("MK8_NATIVE_TOOLS", ROOT / "local/native-tools")) / "zig-x86_64-windows-0.17.0/zig.exe"
    if os.name == "nt" and tools.is_file():
        return [str(tools), "cc"]
    found = shutil.which("cc") or shutil.which("clang")
    return [found] if found else None


class RgbaUploadTests(unittest.TestCase):
    def test_reuses_a_fitting_pending_frame_and_copies_outside_the_lock(self):
        command = compiler()
        if not command:
            self.skipTest("Requires a C compiler")
        function = rgba_upload.NEW
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "rgba.c"
            exe = Path(folder) / ("rgba.exe" if os.name == "nt" else "rgba")
            source.write_text(HARNESS.replace("/*FUNCTION*/", function), encoding="utf-8")
            subprocess.run([*command, "-O1", str(source), "-o", str(exe)], check=True, capture_output=True)
            out = subprocess.run([str(exe)], check=True, capture_output=True, text=True).stdout.split()
        # three buffers (first, growth, after the renderer took one); reuse and growth keep the new pixels;
        # no copy under pending_lock; the lock is released; the texture stays GPU-owned
        self.assertEqual(out, ["3", "1", "1", "0", "0", "1"])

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
