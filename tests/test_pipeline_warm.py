"""Pipelines are recorded once per course, built ahead while that course loads and handed to the game unchanged.

runtime/mk8/graphics/pipeline_warm.c runs in a native harness, in several processes over one data folder: the catalog
(per course, deduplicated, in recorded order, damaged tails written over, another key size starts again, the off
switch) and the pool (the game never gets a pipeline the warm-up has not finished, a late warm-up build is thrown away,
only untaken pipelines are dropped). The prepared exec.c/device.c are checked for the glue."""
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
import pipeline_warm

HARNESS = r'''
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

bool mk8pw_on(void);
void mk8pw_id(const uint64_t spv[6], const void *key, size_t key_size, uint64_t id[2]);
void mk8pw_record(const char *course, const uint64_t spv[6], const void *key, size_t key_size);
size_t mk8pw_course(const char *course, size_t key_size, uint8_t **out);
bool mk8pw_take(const uint64_t id[2], uint64_t *pipe);
bool mk8pw_begin(const uint64_t id[2]);
bool mk8pw_finish(const uint64_t id[2], uint64_t pipe);
size_t mk8pw_drop(uint64_t **pipes);
void mk8pw_counts(uint64_t *recorded, uint64_t *built, uint64_t *taken, uint64_t *late, uint64_t *dropped);
void rt_log(const char *fmt, ...) { va_list a; va_start(a, fmt); vprintf(fmt, a); va_end(a); }

#define CHECK(c, code) do { if (!(c)) { printf("check failed: %s\n", #c); return code; } } while (0)
typedef struct { uint32_t a[40]; uint8_t b[3]; } Key;  // (a stand-in for PipeKey, without the program pointer)
static uint64_t spv(int program, int i) { return 0x1000u * (program + 1) + i + 1; }
static void stages(int program, uint64_t out[6]) {
    for (int i = 0; i < 6; i++) out[i] = i < 4 ? spv(program, i) : 0;  // (no geometry stage)
}
static Key key(int n) { Key k; memset(&k, 0, sizeof k); k.a[0] = n; k.b[2] = (uint8_t)n; return k; }
static int key_of(const uint8_t *recipe) { Key k; memcpy(&k, recipe + 48, sizeof k); return (int)k.a[0]; }

static int catalog(const char *mode, int extra) {
    uint64_t s[6];
    uint8_t *r = NULL;
    if (!strcmp(mode, "record")) {  // (one session on two courses)
        Key k;
        stages(0, s); k = key(1); mk8pw_record("Gu_FirstCircuit", s, &k, sizeof k);
        stages(0, s); k = key(2); mk8pw_record("Gu_FirstCircuit", s, &k, sizeof k);
        stages(0, s); k = key(1); mk8pw_record("Gu_FirstCircuit", s, &k, sizeof k);  // (again: not recorded)
        stages(1, s); k = key(3); mk8pw_record("Gu_FirstCircuit", s, &k, sizeof k);
        stages(0, s); k = key(1); mk8pw_record("Gu_WaterPark", s, &k, sizeof k);     // (another course: recorded)
        k = key(9); mk8pw_record("", s, &k, sizeof k);                                // (no course yet: not recorded)
        uint64_t none[6] = {0};
        mk8pw_record("Gu_WaterPark", none, &k, sizeof k);                             // (no pack identity: not recorded)
        uint64_t recorded, b, t, l, d;
        mk8pw_counts(&recorded, &b, &t, &l, &d);
        CHECK(recorded == 4, 20);
        return 0;
    }
    if (!strcmp(mode, "add")) {  // (a later session: a recipe already there is not recorded again; key <extra> is)
        Key k = key(2);
        stages(0, s);
        mk8pw_record("Gu_FirstCircuit", s, &k, sizeof k);
        k = key(extra);
        mk8pw_record("Gu_FirstCircuit", s, &k, sizeof k);
        uint64_t recorded, b, t, l, d;
        mk8pw_counts(&recorded, &b, &t, &l, &d);
        printf("recorded %llu\n", (unsigned long long)recorded);
        return 0;
    }
    if (!strcmp(mode, "list")) {  // (prints each course's keys in recorded order)
        const char *courses[3] = {"Gu_FirstCircuit", "Gu_WaterPark", "Gu_Nothing"};
        for (int c = 0; c < 3; c++) {
            size_t n = mk8pw_course(courses[c], sizeof(Key), &r);
            printf("%s:", courses[c]);
            for (size_t i = 0; i < n; i++) printf(" %d", key_of(r + i * (48 + sizeof(Key))));
            printf("\n");
            free(r);
        }
        return 0;
    }
    if (!strcmp(mode, "wide")) {  // (a runtime whose key grew: the file starts again)
        uint8_t wide[200] = {7};
        stages(2, s);
        mk8pw_record("Gu_FirstCircuit", s, wide, sizeof wide);
        CHECK(mk8pw_course("Gu_FirstCircuit", sizeof wide, &r) == 1, 22);
        free(r);
        CHECK(mk8pw_course("Gu_FirstCircuit", sizeof(Key), &r) == 0, 23);
        return 0;
    }
    if (!strcmp(mode, "off")) {
        Key k = key(1);
        stages(0, s);
        CHECK(!mk8pw_on(), 24);
        mk8pw_record("Gu_FirstCircuit", s, &k, sizeof k);
        CHECK(mk8pw_course("Gu_FirstCircuit", sizeof k, &r) == 0, 25);
        return 0;
    }
    return 99;
}

static int pool(void) {
    uint64_t s[6], a[2], b[2], c[2], d[2], pipe = 0, *pipes = NULL;
    Key k1 = key(1), k2 = key(2);
    stages(0, s);
    mk8pw_id(s, &k1, sizeof k1, a);
    mk8pw_id(s, &k2, sizeof k2, b);
    stages(1, s);
    mk8pw_id(s, &k1, sizeof k1, c);
    stages(2, s);
    mk8pw_id(s, &k1, sizeof k1, d);
    CHECK(memcmp(a, b, 16) && memcmp(a, c, 16) && memcmp(b, c, 16) && a[0], 1);  // (another key, other stages)
    uint64_t again[2];
    stages(0, s);
    mk8pw_id(s, &k1, sizeof k1, again);
    CHECK(!memcmp(a, again, 16), 2);
    // built ahead, then taken by the game: once
    CHECK(mk8pw_begin(a) && !mk8pw_begin(a), 3);  // (one warm-up build per pipeline)
    CHECK(!mk8pw_take(a, &pipe), 4);              // (not finished: the game builds its own and never waits)
    CHECK(!mk8pw_finish(a, 0xA1), 5);             // (that late copy is the caller's to destroy)
    CHECK(!mk8pw_take(a, &pipe) && !mk8pw_begin(a), 6);  // (the game's from now on)
    CHECK(mk8pw_begin(b) && mk8pw_finish(b, 0xB1), 7);
    CHECK(mk8pw_take(b, &pipe) && pipe == 0xB1, 8);
    CHECK(!mk8pw_take(b, &pipe) && !mk8pw_begin(b), 9);  // (taken once; never built again)
    // a failed build leaves it free; one nobody took is dropped, then may be built again
    CHECK(mk8pw_begin(c) && !mk8pw_finish(c, 0) && mk8pw_begin(c) && mk8pw_finish(c, 0xC1), 10);
    CHECK(mk8pw_begin(d) && mk8pw_finish(d, 0xD1), 11);
    CHECK(mk8pw_take(d, &pipe) && pipe == 0xD1, 12);
    CHECK(mk8pw_drop(&pipes) == 1 && pipes[0] == 0xC1, 13);
    free(pipes);
    CHECK(mk8pw_drop(&pipes) == 0 && !pipes, 14);
    CHECK(mk8pw_begin(c) && mk8pw_finish(c, 0xC2) && mk8pw_take(c, &pipe) && pipe == 0xC2, 15);
    uint64_t recorded, built, taken, late, dropped;
    mk8pw_counts(&recorded, &built, &taken, &late, &dropped);
    CHECK(built == 4 && taken == 3 && late == 1 && dropped == 1, 16);
    // many pipelines: the table grows and keeps every one
    for (uint32_t i = 0; i < 20000; i++) {
        Key k = key((int)i + 100);
        uint64_t id[2];
        mk8pw_id(s, &k, sizeof k, id);
        CHECK(mk8pw_begin(id) && mk8pw_finish(id, 0x10000 + i), 17);
    }
    for (uint32_t i = 0; i < 20000; i += 7) {
        Key k = key((int)i + 100);
        uint64_t id[2];
        mk8pw_id(s, &k, sizeof k, id);
        CHECK(mk8pw_take(id, &pipe) && pipe == 0x10000 + i, 18);
    }
    return 0;
}

int main(int argc, char **argv) {
    const char *mode = argc > 1 ? argv[1] : "pool";
    return !strcmp(mode, "pool") ? pool() : catalog(mode, argc > 2 ? atoi(argv[2]) : 0);
}
'''


class PipelineWarmTests(unittest.TestCase):
    def test_boundaries_are_checked(self):
        with tempfile.TemporaryDirectory() as folder:
            vulkan = Path(folder)/'nvn/vulkan'
            vulkan.mkdir(parents=True)
            for name in ('exec.c', 'device.c'):
                (vulkan/name).write_text('int x;\n', encoding='utf-8')
            with self.assertRaises(ValueError):
                pipeline_warm.prepare(Path(folder))
            # without the stage identities of toolchain/stage_compile.py there is nothing to record
            (vulkan/'exec.c').write_text(pipeline_warm.DECLARE + pipeline_warm.CREATE + pipeline_warm.TAIL,
                                         encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'stage_compile'):
                pipeline_warm.prepare(Path(folder))

    def test_prepared_runtime_hands_built_pipelines_to_the_game(self):
        with tempfile.TemporaryDirectory() as folder:
            runtime = prepare_host_sources(ROOT/'upstream/smm2recomp/recomp', Path(folder)/'host')
            exec_c = (runtime/'nvn/vulkan/exec.c').read_text(encoding='utf-8')
            device_c = (runtime/'nvn/vulkan/device.c').read_text(encoding='utf-8')
            build = exec_c[exec_c.index('static void build_pipeline('):exec_c.index('static void mk8_pipe_record(const PipeKey *k) {')]
            # the game's own creation is the fallback; a taken pipeline counts as created; each is recorded once
            self.assertEqual(exec_c.count('vkCreateGraphicsPipelines(g_vk.dev, g_vk.pcache, 1, &pi, NULL, &pp->pipe)'), 1)
            self.assertIn('mk8_pipe_adopt(k, &pp->pipe) ? VK_SUCCESS', build)
            self.assertEqual(exec_c.count('mk8_pipe_record(&pp->k);'), 1)
            self.assertLess(build.index('mk8_pipe_adopt('), build.index('mk8_pipe_record(&pp->k);'))
            # warm-up threads neither record nor take; they yield to the game on both systems
            self.assertIn('if (pw_warming || !mk8pw_on() || !k || !k->prog) return false;', exec_c)
            worker = exec_c[exec_c.index('static void *pw_worker'):exec_c.index('static void pw_warm_course')]
            self.assertIn('pw_warming = 1;', worker)
            self.assertIn('nice(10)', worker)
            self.assertIn('#elif defined(_WIN32)\n    SetThreadPriority(GetCurrentThread(), -2);', worker)
            self.assertIn('__declspec(dllimport) int __stdcall SetThreadPriority(void *thread, int priority);', exec_c)
            # a private program's layout is the shared one, released (not destroyed) when nothing was built with it
            done = exec_c[exec_c.index('static void pw_program_done(Prog *p, bool failed) {'):
                          exec_c.index('typedef struct {\n    const char *course;')]
            self.assertIn('mk8_layout_release(g_vk.dev, p->layout, p->set_layout);', done)
            self.assertNotIn('vkDestroyPipelineLayout', done)
            self.assertIn('if (!p->vs || !p->fs || (w[2] && !p->gs))', exec_c)
            # the stage identities come from the program's compile
            self.assertIn('uint64_t mk8_spv[3][2];', exec_c)
            self.assertIn('mk8_program_spirv(mk8_src, mk8_out, mk8_n, p->mk8_spv);', exec_c)
            self.assertIn('mk8_pipeline_warm_start(); frame_end(shot_path, 0);', device_c)
            self.assertIn('mk8_pipeline_warm_start(); frame_end(shot_path, present_at_ns', device_c)
            # a second preparation of the same tree changes nothing
            pipeline_warm.prepare(runtime)
            self.assertEqual((runtime/'nvn/vulkan/exec.c').read_text(encoding='utf-8'), exec_c)
            self.assertEqual((runtime/'nvn/vulkan/device.c').read_text(encoding='utf-8'), device_c)

    @unittest.skipUnless(DEFAULT_COMPILER.is_file(), 'Native C compiler required')
    def test_catalog_and_pool(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder)
            runtime = prepare_host_sources(ROOT/'upstream/smm2recomp/recomp', out/'host')
            harness = out/'harness.c'
            harness.write_text(HARNESS, encoding='utf-8')
            exe = out/'harness.exe'
            subprocess.run([str(DEFAULT_COMPILER), 'cc', '-target', 'x86_64-windows-gnu', '-O1', '-UNDEBUG',
                            '-I'+str(runtime), str(harness), str(ROOT/'runtime/mk8/graphics/pipeline_warm.c'),
                            '-o', str(exe)], env=compiler_env(), check=True, capture_output=True)
            env = {k: v for k, v in os.environ.items() if not k.startswith(('MK8_', 'LARECOMP_'))}

            def run(work, *args, extra=None):
                result = subprocess.run([str(exe), *args], cwd=work, env={**env, 'MK8_PIPELINE_WARM': '1', **(extra or {})},
                                        capture_output=True, text=True, timeout=120)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                return result.stdout

            work = out/'data'
            work.mkdir()
            run(work, 'pool')
            run(work, 'record')
            listed = run(work, 'list')
            self.assertIn('Gu_FirstCircuit: 1 2 3\n', listed)
            self.assertIn('Gu_WaterPark: 1\n', listed)
            self.assertIn('Gu_Nothing:\n', listed)
            self.assertIn('recorded 1\n', run(work, 'add', '4'))
            self.assertIn('recorded 0\n', run(work, 'add', '4'))
            self.assertIn('Gu_FirstCircuit: 1 2 3 4\n', run(work, 'list'))
            catalog = work/'cache/pipeline_recipes3.bin'
            # a session cut short while writing: the half record is ignored and written over by the next one
            whole = catalog.stat().st_size
            record = (whole - 32) // 5
            with catalog.open('ab') as f:
                f.write(b'RCPE' + bytes(70))
            self.assertIn('Gu_FirstCircuit: 1 2 3 4\n', run(work, 'list'))
            added = run(work, 'add', '5')
            self.assertIn('bytes after the last whole recipe are written over', added)
            self.assertIn('recorded 1\n', added)
            self.assertEqual(catalog.stat().st_size, whole + record)
            self.assertIn('Gu_FirstCircuit: 1 2 3 4 5\n', run(work, 'list'))
            # one damaged byte in a record: that record and every later one are gone, the earlier ones kept
            data = bytearray(catalog.read_bytes())
            data[32 + 2 * record + 60] ^= 0x40
            catalog.write_bytes(bytes(data))
            self.assertIn('Gu_FirstCircuit: 1 2\n', run(work, 'list'))
            self.assertIn('Gu_WaterPark:\n', run(work, 'list'))
            # another key size: a new file
            run(work, 'wide')
            # off: nothing recorded or read
            off = out/'off'
            off.mkdir()
            run(off, 'off', extra={'MK8_PIPELINE_WARM': '0'})
            self.assertFalse((off/'cache/pipeline_recipes3.bin').exists())
            # off by default (opt-in)
            result = subprocess.run([str(exe), 'off'], cwd=off, env=env, capture_output=True, text=True, timeout=60)
            self.assertEqual(result.returncode, 0, result.stdout)
            self.assertFalse((off/'cache/pipeline_recipes3.bin').exists())


if __name__ == '__main__':
    unittest.main()
