"""A program's stages compile to the same SPIR-V, the cached ones without a compile and two new ones at once.

runtime/mk8/graphics/stage_compile.c runs in a native harness over stub compilers that take 150 ms a stage: from 3
logical cores up, a new vertex and fragment stage are compiled together (in about one stage's time, on two threads);
with 2 or MK8_PARALLEL_STAGES=0, one after the other. Each stage's pack identity comes back, and upstream's
order holds (no fragment stage without a vertex stage, the geometry stage last). The prepared exec.c is checked for
the call."""
from pathlib import Path
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'toolchain'))
from host import prepare_host_sources
from native import DEFAULT_COMPILER, compiler_env
import stage_compile

HARNESS = r'''
#include <pthread.h>
#include <stdarg.h>
#include <stdatomic.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

void mk8_program_spirv(const char *src[3], uint32_t *out[3], size_t n[3], uint64_t id[3][2]);
void mk8_program_spirv_counts(uint64_t *parallel, uint64_t *serial, int *helpers);

static _Thread_local uint64_t t_id;
static _Atomic int compiles, lookups, running, overlap;
static const char *fail_on = "";
static uint64_t now_ms(void) { struct timespec t; timespec_get(&t, TIME_UTC); return t.tv_sec * 1000ull + t.tv_nsec / 1000000; }
static uint64_t ident(const char *src) { return 0x5000u + (unsigned char)src[0]; }
static uint32_t *spirv(const char *src, size_t *n) {
    uint32_t *w = malloc(8);
    w[0] = 0x07230203u, w[1] = (unsigned char)src[0];
    *n = 2;
    return w;
}
// (cached: sources starting with 'c'; the lookup leaves the identity, hit or miss, like the pack)
uint32_t *vk_spirv_lookup(const char *src, int stage, size_t *n) {
    (void)stage;
    atomic_fetch_add(&lookups, 1);
    t_id = ident(src);
    return src[0] == 'c' ? spirv(src, n) : NULL;
}
uint32_t *vk_glsl_to_spirv(const char *src, int stage, const char *name, size_t *n) {
    (void)stage, (void)name;
    t_id = ident(src);
    atomic_fetch_add(&compiles, 1);
    if (atomic_fetch_add(&running, 1) > 0) atomic_store(&overlap, 1);
    usleep(150000);
    atomic_fetch_sub(&running, 1);
    return strchr(fail_on, src[0]) ? NULL : spirv(src, n);
}
void mk8_spirv_take_identity(uint64_t out[2]) {
    if (out) out[0] = t_id, out[1] = t_id ^ 0xFFFF;
    t_id = 0;
}
int mk8_usable_cores(void) { return atoi(getenv("CORES")); }
void rt_log(const char *fmt, ...) { va_list a; va_start(a, fmt); vprintf(fmt, a); va_end(a); }
bool mk8_build_priority_on(void) { return true; }

#define CHECK(c, code) do { if (!(c)) { printf("check failed: %s\n", #c); return code; } } while (0)
static int run(const char *v, const char *f, const char *g, uint32_t *out[3], uint64_t id[3][2], uint64_t *ms) {
    const char *src[3] = {v, f, g};
    size_t n[3];
    atomic_store(&compiles, 0), atomic_store(&lookups, 0), atomic_store(&overlap, 0);
    uint64_t t0 = now_ms();
    mk8_program_spirv(src, out, n, id);
    *ms = now_ms() - t0;
    for (int s = 0; s < 3; s++) {
        if (out[s] && (n[s] != 2 || out[s][1] != (unsigned char)src[s][0])) return 1;  // (each stage its own SPIR-V)
    }
    return 0;
}

int main(int argc, char **argv) {
    const char *mode = argc > 1 ? argv[1] : "";
    uint32_t *out[3];
    uint64_t id[3][2], ms, parallel, serial;
    int helpers;
    if (!strcmp(mode, "cached")) {  // (every stage cached: no compile, no helper needed)
        CHECK(!run("cv", "cf", NULL, out, id, &ms) && out[0] && out[1] && !out[2], 1);
        CHECK(compiles == 0 && lookups == 2 && ms < 100, 2);
        CHECK(id[0][0] == ident("cv") && id[1][0] == ident("cf") && !id[2][0], 3);
        return 0;
    }
    if (!strcmp(mode, "both")) {  // (two new stages: printed for the test, which knows the cores)
        CHECK(!run("nv", "nf", NULL, out, id, &ms) && out[0] && out[1], 4);
        CHECK(compiles == 2 && id[0][0] == ident("nv") && id[1][0] == ident("nf"), 5);
        CHECK(id[0][1] == (ident("nv") ^ 0xFFFF) && id[1][1] == (ident("nf") ^ 0xFFFF), 6);
        mk8_program_spirv_counts(&parallel, &serial, &helpers);
        printf("helpers %d overlap %d parallel %llu serial %llu ms %llu\n", helpers, (int)overlap,
               (unsigned long long)parallel, (unsigned long long)serial, (unsigned long long)ms);
        // a second program after the first: the helper is free again
        CHECK(!run("mv", "mf", NULL, out, id, &ms) && out[0] && out[1] && compiles == 2, 7);
        return 0;
    }
    if (!strcmp(mode, "one")) {  // (only one new stage: compiled here, the cached one not compiled)
        CHECK(!run("cv", "nf", NULL, out, id, &ms) && out[0] && out[1] && compiles == 1 && !overlap, 8);
        CHECK(!run("nv", "cf", NULL, out, id, &ms) && out[0] && out[1] && compiles == 1, 9);
        return 0;
    }
    if (!strcmp(mode, "geometry")) {  // (the geometry stage last, after both others)
        CHECK(!run("nv", "nf", "ng", out, id, &ms) && out[0] && out[1] && out[2] && compiles == 3, 10);
        CHECK(id[2][0] == ident("ng"), 11);
        return 0;
    }
    if (!strcmp(mode, "fail")) {  // (as upstream: no fragment stage without a vertex stage, no geometry without both)
        fail_on = "x";
        CHECK(!run("xv", "nf", "ng", out, id, &ms) && !out[0] && !out[1] && !out[2], 12);
        CHECK(!run("xv", "cf", "ng", out, id, &ms) && !out[0] && !out[1] && !out[2], 13);
        CHECK(!run("nv", "xf", "ng", out, id, &ms) && out[0] && !out[1] && !out[2] && compiles == 2, 14);
        return 0;
    }
    return 99;
}
'''


class StageCompileTests(unittest.TestCase):
    def test_boundaries_are_checked(self):
        with tempfile.TemporaryDirectory() as folder:
            exec_c = Path(folder)/'nvn/vulkan/exec.c'
            exec_c.parent.mkdir(parents=True)
            exec_c.write_text(stage_compile.PROG_END + stage_compile.COMPILE, encoding='utf-8')
            with self.assertRaises(ValueError):
                stage_compile.prepare(Path(folder))
            exec_c.write_text(stage_compile.PROG_END + stage_compile.COMPILE + stage_compile.STAGES, encoding='utf-8')
            stage_compile.prepare(Path(folder))
            once = exec_c.read_text(encoding='utf-8')
            stage_compile.prepare(Path(folder))
            self.assertEqual(exec_c.read_text(encoding='utf-8'), once)

    @unittest.skipUnless(DEFAULT_COMPILER.is_file(), 'Native C compiler required')
    def test_stages_compile_once_and_together(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder)
            runtime = prepare_host_sources(ROOT/'upstream/smm2recomp/recomp', out/'host')
            exec_c = (runtime/'nvn/vulkan/exec.c').read_text(encoding='utf-8')
            compile_program = exec_c[exec_c.index('static void compile_program(void *arg) {'):
                                     exec_c.index('static void translate_program(void *arg) {')]
            self.assertIn('mk8_program_spirv(mk8_src, mk8_out, mk8_n, p->mk8_spv);', compile_program)
            self.assertNotIn('vk_glsl_to_spirv', compile_program)
            shaders = (runtime/'nvn/vulkan/shaders.c').read_text(encoding='utf-8')
            self.assertLess(shaders.index('uint32_t *vk_spirv_lookup('), shaders.index('uint32_t *vk_glsl_to_spirv('))
            harness = out/'harness.c'
            harness.write_text(HARNESS, encoding='utf-8')
            exe = out/'harness.exe'
            subprocess.run([str(DEFAULT_COMPILER), 'cc', '-target', 'x86_64-windows-gnu', '-O1', '-UNDEBUG',
                            '-I'+str(runtime), str(harness), str(ROOT/'runtime/mk8/graphics/stage_compile.c'),
                            '-o', str(exe)],
                           env=compiler_env(), check=True, capture_output=True)
            env = {k: v for k, v in os.environ.items() if not k.startswith(('MK8_', 'LARECOMP_'))}

            def run(mode, cores, extra=None):
                result = subprocess.run([str(exe), mode], env={**env, 'CORES': str(cores), **(extra or {})},
                                        capture_output=True, text=True, timeout=60)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                return result.stdout

            for mode in ('cached', 'one', 'geometry', 'fail'):
                for cores in (2, 4):
                    with self.subTest(mode=mode, cores=cores):
                        run(mode, cores)
            together = run('both', 4)
            self.assertIn('helpers 1 overlap 1 parallel 1 serial 0', together)
            self.assertLess(int(together.split('ms ')[1]), 280)  # (one stage's 150 ms, not two)
            self.assertIn('helpers 4 overlap 1 parallel 1', run('both', 32))
            for cores, extra in ((2, None), (4, {'MK8_PARALLEL_STAGES': '0'})):
                with self.subTest(cores=cores, extra=extra):
                    alone = run('both', cores, extra)
                    self.assertIn('helpers 0 overlap 0 parallel 0 serial 1', alone)
                    self.assertGreaterEqual(int(alone.split('ms ')[1]), 290)


if __name__ == '__main__':
    unittest.main()
