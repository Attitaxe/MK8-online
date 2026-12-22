"""Compiled SPIR-V stored in cache/spirv.pack comes back identical, only for the same source, and never damaged.

Runs runtime/mk8/graphics/spirv_pack.c in a native harness, in several processes over the same data folder, and
checks that the prepared nvn/vulkan/shaders.c asks the pack before its per-file cache."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'toolchain'))
from host import prepare_host_sources
from native import DEFAULT_COMPILER, compiler_env
import spirv_pack

HARNESS = r'''
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

bool mk8_spirv_pack_on(void);
uint32_t *mk8_spirv_load(uint64_t key, const char *src, int stage, size_t *nwords);
bool mk8_spirv_store(uint64_t key, const char *src, int stage, const uint32_t *spv, size_t nwords, bool from_folder);
bool mk8_spirv_has(uint64_t key);
size_t mk8_spirv_pack_entries(void);
long mk8_spirv_pack_record(uint64_t key);
void mk8_spirv_pack_counts(uint64_t *read, uint64_t *stored);
void mk8_spirv_take_identity(uint64_t out[2]);
uint32_t *mk8_spirv_load_checked(uint64_t key, uint64_t check, size_t *nwords);
void rt_log(const char *fmt, ...) { va_list a; va_start(a, fmt); vprintf(fmt, a); va_end(a); }
uint64_t plat_now_ns(void) { struct timespec t; timespec_get(&t, TIME_UTC); return (uint64_t)t.tv_sec * 1000000000ull + t.tv_nsec; }

static void flip(long offset) {  // (one byte of the pack, from outside)
    FILE *f = fopen("cache/spirv.pack", "r+b");
    fseek(f, offset, SEEK_SET);
    int c = fgetc(f);
    fseek(f, offset, SEEK_SET);
    fputc(c ^ 0x20, f);
    fclose(f);
}
#define CHECK(c, code) do { if (!(c)) { printf("check failed: %s\n", #c); return code; } } while (0)

static uint32_t a[64], b[300];
static const char *SA = "void main() { gl_Position = vec4(0.0); }", *SB = "void main() { color = vec4(1.0); }";
enum { KA = 0x1234, KB = 0x5678 };

static int same(uint32_t *got, size_t n, const uint32_t *want, size_t wn) {
    int ok = got && n == wn && !memcmp(got, want, wn * 4);
    free(got);
    return ok;
}

int main(int argc, char **argv) {
    const char *mode = argc > 1 ? argv[1] : "first";
    for (int i = 0; i < 64; i++) a[i] = 0x01000000u + i;
    for (int i = 0; i < 300; i++) b[i] = 0x02000000u + i * 7;
    a[0] = b[0] = 0x07230203u;  // (SPIR-V magic)
    size_t n = 0;
    uint64_t read, stored;
    if (!strcmp(mode, "count")) return 100 + (int)mk8_spirv_pack_entries();
    if (!strcmp(mode, "off")) {  // (MK8_SPIRV_PACK=0: nothing served, nothing kept, the caller keeps files)
        CHECK(!mk8_spirv_pack_on(), 40);
        CHECK(!mk8_spirv_store(KA, SA, 0, a, 64, false), 41);
        CHECK(!mk8_spirv_load(KA, SA, 0, &n) && !mk8_spirv_has(KA), 42);
        return 0;
    }
    if (!strcmp(mode, "again")) {  // (a later session: everything stored comes back)
        CHECK(mk8_spirv_pack_entries() == 2 && mk8_spirv_has(KA) && mk8_spirv_has(KB), 50);
        uint32_t *got = mk8_spirv_load(KA, SA, 0, &n);
        CHECK(same(got, n, a, 64), 51);
        got = mk8_spirv_load(KB, SB, 1, &n);
        CHECK(same(got, n, b, 300), 52);
        mk8_spirv_pack_counts(&read, &stored);
        CHECK(read == 2 && stored == 0, 53);
        return 100 + (int)mk8_spirv_pack_entries();
    }
    CHECK(mk8_spirv_pack_on() && mk8_spirv_pack_entries() == 0, 1);
    CHECK(!mk8_spirv_load(KA, SA, 0, &n) && !mk8_spirv_has(KA), 2);
    CHECK(mk8_spirv_store(KA, SA, 0, a, 64, false) && mk8_spirv_pack_entries() == 1 && mk8_spirv_has(KA), 3);
    uint32_t *got = mk8_spirv_load(KA, SA, 0, &n);
    CHECK(same(got, n, a, 64), 4);
    // the same key for another source or stage (a hash collision): not served
    CHECK(!mk8_spirv_load(KA, SB, 0, &n) && !mk8_spirv_load(KA, SA, 1, &n), 5);
    CHECK(mk8_spirv_store(KB, SB, 1, b, 300, true) && mk8_spirv_pack_entries() == 2, 6);
    got = mk8_spirv_load(KB, SB, 1, &n);
    CHECK(same(got, n, b, 300), 7);
    // a lookup leaves its identity to the thread (hit or miss, then forgotten); the identity alone reads it back
    uint64_t idb[2], ida[2], none[2];
    mk8_spirv_take_identity(idb);
    mk8_spirv_take_identity(none);
    CHECK(idb[0] == KB && idb[1] && !none[0] && !none[1], 30);
    CHECK(!mk8_spirv_load(0x4444, SA, 0, &n), 31);
    mk8_spirv_take_identity(ida);
    CHECK(ida[0] == 0x4444 && ida[1] && ida[1] != idb[1], 32);
    got = mk8_spirv_load_checked(KB, idb[1], &n);
    CHECK(same(got, n, b, 300), 33);
    CHECK(!mk8_spirv_load_checked(KB, idb[1] ^ 1, &n) && !mk8_spirv_load_checked(KA, idb[1], &n), 34);
    // not SPIR-V, too short, no key: never stored or never served
    uint32_t junk[16] = {0};
    CHECK(mk8_spirv_store(0x9999, SA, 0, junk, 16, false) && !mk8_spirv_load(0x9999, SA, 0, &n), 8);
    CHECK(!mk8_spirv_store(0x7777, SA, 0, a, 5, false) && !mk8_spirv_store(0, SA, 0, a, 64, false), 9);
    // a damaged record is never served: the check hash, a word of the body, the length (each time a fresh record:
    // the shader is stored again and that one serves)
    long offsets[3] = {16, 32 + 4 * 10, 4};
    for (int i = 0; i < 3; i++) {
        long at = mk8_spirv_pack_record(KA);
        CHECK(at > 0, 10);
        flip(at + offsets[i]);
        CHECK(!mk8_spirv_load(KA, SA, 0, &n), 11);
        CHECK(mk8_spirv_store(KA, SA, 0, a, 64, false) && mk8_spirv_pack_record(KA) > at, 12);
        got = mk8_spirv_load(KA, SA, 0, &n);
        CHECK(same(got, n, a, 64), 13);
    }
    mk8_spirv_pack_counts(&read, &stored);
    CHECK(read == 5 && stored == 6, 14);
    return 100 + (int)mk8_spirv_pack_entries();
}
'''


class SpirvPackTests(unittest.TestCase):
    def test_boundaries_are_checked(self):
        with tempfile.TemporaryDirectory() as folder:
            shaders = Path(folder)/'nvn/vulkan/shaders.c'
            shaders.parent.mkdir(parents=True)
            shaders.write_text(spirv_pack.INCLUDE + spirv_pack.LOAD + spirv_pack.CACHED, encoding='utf-8')
            with self.assertRaises(ValueError):
                spirv_pack.prepare(Path(folder))
            shaders.write_text(spirv_pack.INCLUDE + spirv_pack.LOAD + spirv_pack.STORE + spirv_pack.CACHED
                               + spirv_pack.GLSL_TO_SPIRV, encoding='utf-8')
            spirv_pack.prepare(Path(folder))
            once = shaders.read_text(encoding='utf-8')
            spirv_pack.prepare(Path(folder))  # (a second preparation changes nothing)
            self.assertEqual(shaders.read_text(encoding='utf-8'), once)

    @unittest.skipUnless(DEFAULT_COMPILER.is_file(), 'Native compiler required')
    def test_shaders_come_back_identical_and_only_for_the_same_source(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder)
            runtime = prepare_host_sources(ROOT/'upstream/smm2recomp/recomp', out/'host')
            shaders = (runtime/'nvn/vulkan/shaders.c').read_text(encoding='utf-8')
            # the pack first, then the old file (moved into the pack); new shaders into the pack, a file only
            # when the pack cannot take them; the compile-ahead asks the pack's index
            load = shaders.index('mk8_spirv_load(h, src, stage, nwords)')
            self.assertLess(load, shaders.index('out = nocache ? NULL : cache_load(h, nwords);'))
            self.assertIn('mk8_spirv_store(h, src, stage, out, *nwords, true); return out;', shaders)
            self.assertIn('if (!nocache && !mk8_spirv_store(h, src, stage, out, *nwords, false)) '
                          'cache_store(h, out, *nwords);', shaders)
            self.assertIn('if (mk8_spirv_has(src_hash(src, stage))) return true;', shaders)
            harness = out/'harness.c'
            harness.write_text(HARNESS, encoding='utf-8')
            exe = out/'harness.exe'
            subprocess.run([str(DEFAULT_COMPILER), 'cc', '-target', 'x86_64-windows-gnu', '-O1', '-UNDEBUG',
                            '-I'+str(runtime), str(harness), str(ROOT/'runtime/mk8/graphics/spirv_pack.c'),
                            '-o', str(exe)], env=compiler_env(), check=True, capture_output=True)
            env = {k: v for k, v in os.environ.items() if not k.startswith(('MK8_', 'LARECOMP_'))}

            def run(folder, *args, extra=None):
                return subprocess.run([str(exe), *args], cwd=folder, env={**env, **(extra or {})},
                                      capture_output=True, text=True, timeout=120)

            work = out/'data'
            work.mkdir()
            first = run(work)
            self.assertEqual(first.returncode, 103, first.stdout)
            self.assertIn('[mk8:spirv] SPIR-V pack on: 0 shaders', first.stdout)
            pack = work/'cache/spirv.pack'
            # a session cut short while writing: garbage after the last record is ignored and written over
            with pack.open('ab') as f:
                f.write(b'SREC' + (40).to_bytes(4, 'little') + bytes(30))
            third = run(work, 'count')
            self.assertEqual(third.returncode, 103, third.stdout)
            self.assertIn('bytes after the last whole record are written over', third.stdout)
            # another pack version: nothing of it served, a new pack
            with pack.open('r+b') as f:
                f.seek(8)
                f.write((99).to_bytes(4, 'little'))
            self.assertEqual(run(work, 'count').returncode, 100)
            # off: nothing served or kept
            off = out/'off'
            off.mkdir()
            result = run(off, 'off', extra={'MK8_SPIRV_PACK': '0'})
            self.assertEqual(result.returncode, 0, result.stdout)
            self.assertIn('SPIR-V pack off', result.stdout)
            self.assertFalse((off/'cache/spirv.pack').exists())

    @unittest.skipUnless(DEFAULT_COMPILER.is_file(), 'Native compiler required')
    def test_a_later_session_reads_what_an_earlier_one_stored(self):
        harness_main = HARNESS.replace('int main(int argc, char **argv) {', 'int harness_main(int argc, char **argv) {')
        session = harness_main + r'''
int main(int argc, char **argv) {
    if (argc > 1 && !strcmp(argv[1], "store")) {  // (two shaders stored by one session)
        for (int i = 0; i < 64; i++) a[i] = 0x01000000u + i;
        for (int i = 0; i < 300; i++) b[i] = 0x02000000u + i * 7;
        a[0] = b[0] = 0x07230203u;
        return mk8_spirv_store(KA, SA, 0, a, 64, false) && mk8_spirv_store(KB, SB, 1, b, 300, false) ? 0 : 1;
    }
    return harness_main(argc, argv);
}
'''
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder)
            runtime = prepare_host_sources(ROOT/'upstream/smm2recomp/recomp', out/'host')
            harness = out/'session.c'
            harness.write_text(session, encoding='utf-8')
            exe = out/'session.exe'
            subprocess.run([str(DEFAULT_COMPILER), 'cc', '-target', 'x86_64-windows-gnu', '-O1', '-UNDEBUG',
                            '-I'+str(runtime), str(harness), str(ROOT/'runtime/mk8/graphics/spirv_pack.c'),
                            '-o', str(exe)], env=compiler_env(), check=True, capture_output=True)
            env = {k: v for k, v in os.environ.items() if not k.startswith(('MK8_', 'LARECOMP_'))}
            work = out/'data'
            work.mkdir()

            def run(*args):
                return subprocess.run([str(exe), *args], cwd=work, env=env, capture_output=True, text=True, timeout=120)

            self.assertEqual(run('store').returncode, 0)
            again = run('again')
            self.assertEqual(again.returncode, 102, again.stdout)
            self.assertIn('[mk8:spirv] SPIR-V pack on: 2 shaders', again.stdout)


if __name__ == '__main__':
    unittest.main()
