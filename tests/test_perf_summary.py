"""A performance report carries a frame time summary per course and per session (runtime/mk8/graphics/perf_summary.c)."""
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'toolchain'))
import perf_summary  # noqa: E402
from host import prepare_host_sources  # noqa: E402
from native import DEFAULT_COMPILER, TARGET_FLAGS, cc, compiler_env  # noqa: E402

DRIVER = r'''
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
extern _Atomic uint64_t mk8_perf_compiles;
void mk8_perf_frame(double gap_s, const char *level);
void mk8_perf_report(void);
void romfs_file_read_hook(const char *path);
const char *game_level_name(void);
int main(void) {
    mk8_perf_frame(0, game_level_name());                       // first present: no previous frame
    romfs_file_read_hook("Course/Gu_FirstCircuit/course_model.szs");
    romfs_file_read_hook("Course/Common/item.szs");               // shared folder: not a course
    if (strcmp(game_level_name(), "Gu_FirstCircuit")) return 1;
    mk8_perf_frame(0.400, game_level_name());                   // loading: course entry
    for (int i = 0; i < 1000; ++i) mk8_perf_frame(1.0 / 60, game_level_name());
    atomic_fetch_add(&mk8_perf_compiles, 1);
    mk8_perf_frame(0.150, game_level_name());                   // mid-race shader compile
    mk8_perf_frame(0.060, game_level_name());
    mk8_perf_frame(3.0, game_level_name());                     // minimized: a pause, outside the stats
    romfs_file_read_hook("romfs/Course/Gu_MarioCircuit/course.kcl");
    for (int i = 0; i < 600; ++i) mk8_perf_frame(1.0 / 30, game_level_name());
    mk8_perf_report();
    return 0;
}
'''


class PerfSummaryTests(unittest.TestCase):
    def test_prepared_runtime_feeds_and_reports_the_summary(self):
        with tempfile.TemporaryDirectory() as folder:
            runtime = prepare_host_sources(ROOT/'upstream/smm2recomp/recomp', Path(folder)/'host')
            device = (runtime/'nvn/vulkan/device.c').read_text(encoding='utf-8')
            execute = (runtime/'nvn/vulkan/exec.c').read_text(encoding='utf-8')
        self.assertIn(perf_summary.FRAME_NEW, device)
        self.assertIn(perf_summary.EXIT_NEW, device)
        self.assertEqual(execute.count(perf_summary.COMPILE_NEW), 3)

    @unittest.skipUnless(DEFAULT_COMPILER.is_file(), 'Native compiler required')
    def test_course_and_session_lines(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder)
            (out/'rt.h').write_text('#include <stdio.h>\n#define LOG(...) printf(__VA_ARGS__)\n', encoding='utf-8')
            (out/'driver.c').write_text(DRIVER, encoding='utf-8')
            exe = out/'perf.exe'
            subprocess.run([*cc(), *TARGET_FLAGS, '-O1', '-I' + str(out),
                            str(ROOT/'runtime/mk8/graphics/perf_summary.c'), str(out/'driver.c'), '-o', str(exe)],
                           env=compiler_env(), check=True)
            lines = subprocess.run([str(exe)], capture_output=True, text=True, check=True, timeout=20).stdout.splitlines()
        first, second, session = lines
        self.assertTrue(first.startswith('[mk8:perf] course Gu_FirstCircuit: 1003 frames'), first)
        # the 400 ms load and the 150 ms compile are both over 100 ms, one at entry and one with a compile
        self.assertIn('over 100 ms 2 (1 with shader compiles, 1 at course entry)', first)
        self.assertIn('over 50 ms 3', first)
        self.assertIn('worst 400 ms; pauses over 2 s 1', first)
        # the 10 slowest of 1003 frames are the 3 long ones and 7 ordinary 60 fps ones; the 0.1% low is the worst
        # frame, read from the last histogram bucket (250 ms and over)
        self.assertIn('1% low 61 fps, 0.1% low 4 fps', first)
        self.assertTrue(second.startswith('[mk8:perf] course Gu_MarioCircuit: 600 frames, 30.'), second)
        # MK8 steps its world once per frame: 30 FPS is the game at half speed
        self.assertIn('fps average (estimated game speed 50%)', second)
        self.assertIn('fps average (estimated game speed 9', first)
        self.assertTrue(session.startswith('[mk8:perf] session: 1603 frames'), session)
        average = float(re.search(r'([\d.]+) fps average', session).group(1))
        self.assertTrue(40 < average < 50, session)

    @unittest.skipUnless(DEFAULT_COMPILER.is_file(), 'Native compiler required')
    def test_incident_history_is_bounded_and_game_images_are_optional(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder)
            (out/'net').mkdir()
            (out/'nvn/vulkan').mkdir(parents=True)
            (out/'net/mk8_social.h').write_bytes((ROOT/'runtime/mk8/net/social.h').read_bytes())
            (out/'nvn/vulkan/incident.h').write_bytes((ROOT/'runtime/mk8/graphics/incident.h').read_bytes())
            (out/'driver.c').write_text(r"""
#include <assert.h>
#include <stdio.h>
#include <stdint.h>
#include <stdatomic.h>
static uint64_t ticks;
#define SDL_GetTicks() ticks
#define LOG(...) printf(__VA_ARGS__)
#include "nvn/vulkan/incident.h"
#ifndef _WIN32
#define _putenv_s(key, value) setenv(key, value, 1)
#endif
_Atomic uint64_t mk8_perf_compiles;
int main(int argc, char **argv) {
    char path[128] = "";
    assert(!mk8_incident_request());
    if (argc > 1 && !strcmp(argv[1], "disabled")) {
        incident_tick(1, 1, 0, "CourseA");
        incident_tick(2, 6000, 150, "CourseA");
        assert(incident_count == 0 && !hitch_timeline.log[0]);
        return 0;
    }
    _putenv_s("MK8_INCIDENT_DIR", ".");
    if (argc > 1) {
        incident_tick(1, 1, 0, "Gu_Menu");
        incident_tick(2, 6000, 150, "Gu_Menu");
        incident_tick(3, 6100, 100, "CourseA");
        incident_tick(4, 10900, 140, "CourseA");
        incident_tick(5, 13000, 2000, "CourseA");
        incident_tick(6, 17000, 160, "CourseA");
        incident_tick(7, 18100, 100.00000001, "CourseA");
        incident_mark(8, false, path, sizeof path, 1280, 720);
        incident_tick(8, 18300, 200, "CourseA");
        assert(!hitch_timeline.log[0]);
        mk8_perf_compiles = 2;
        ticks = 18500;
        incident_tick(9, ticks, 200, "CourseA");
        assert(hitch_timeline.start == ticks && incident_id == 0);
        _putenv_s("MK8_INCIDENT_PNG","1");
        assert(mk8_incident_request());
        ticks += 10;
        assert(incident_mark(10, true, path, sizeof path, 1280, 720));
        for (; ticks <= 23600; ticks += 10) incident_tick(ticks/10, ticks, 10, "CourseA");
        incident_tick(2400, 24000, 400, "CourseA");
        assert(!hitch_timeline.start && incident_id == 1);
        return 0;
    }
    for (ticks = 0; ticks < 50000; ticks += 10)
        incident_tick(ticks/10, ticks, 10, "CourseA");
    for (int i=1; i<=4; ++i) {
        assert(mk8_incident_request());
        if (i==2) _putenv_s("MK8_INCIDENT_PNG","1");
        assert(incident_mark(ticks/10, i!=3, path, sizeof path, 1280, 720) == (i==2));
        if (i==2) assert(!strcmp(path,"./incident-2.png"));
        for (int j=0; j<=500; ++j, ticks+=10) {
            incident_tick(ticks/10, ticks, 10, "CourseB");
            if (j==100) assert(mk8_incident_request());
        }
    }
    return 0;
}
""", encoding='utf-8')
            exe = out/'incident.exe'
            subprocess.run([*cc(), *TARGET_FLAGS, '-O1', '-UNDEBUG',
                            str(out/'driver.c'),'-o',str(exe)], env=compiler_env(), check=True)
            env = compiler_env()
            for key in ('MK8_INCIDENT_DIR','MK8_INCIDENT_PNG'):
                env.pop(key, None)
            subprocess.run([str(exe), 'disabled'], cwd=out, env=env, check=True, timeout=15)
            subprocess.run([str(exe)], cwd=out, env=env, check=True, timeout=15)
            self.assertEqual(len(list(out.glob('incident-*.log'))), 3)
            lines = (out/'incident-1.log').read_text().splitlines()
            self.assertIn('screenshot_requested=0', lines[0])
            self.assertTrue(lines[2].startswith('-30000 2000 '))
            self.assertTrue(lines[-2].startswith('5000 5500 '))
            self.assertEqual(lines[-1], 'end')
            self.assertFalse((out/'hitch.log').exists())
            subprocess.run([str(exe), 'auto'], cwd=out, env=env, check=True, timeout=15)
            hitch = (out/'hitch.log').read_text().splitlines()
            self.assertIn('frame=9 ticks_ms=18500 gap_ms=200.00 compile_delta=2', hitch[0])
            self.assertIn('0 9 200.00 2 CourseA', hitch)
            self.assertTrue(hitch[-2].startswith('5000 '))
            self.assertEqual(hitch[-1], 'end')
            self.assertEqual((out/'incident-1.log').read_text().splitlines()[-1], 'end')

    def test_changed_boundaries_are_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            vulkan = Path(folder)/'nvn/vulkan'
            vulkan.mkdir(parents=True)
            for name in ('device.c', 'exec.c'):
                (vulkan/name).write_text('int x;\n', encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'boundary changed'):
                perf_summary.prepare(Path(folder))


if __name__ == '__main__':
    unittest.main()
