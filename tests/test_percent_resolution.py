"""25%, 50% and 75% draw close to that share of the screen; the other resolutions keep their scale."""
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'toolchain'))
import percent_resolution  # noqa: E402
from host import prepare_host_sources  # noqa: E402
from native import DEFAULT_COMPILER, TARGET_FLAGS, cc, compiler_env  # noqa: E402

DRIVER = r'''
#include <assert.h>
#include <stdio.h>
double mk8_ultrawide_present_mode(void) { return 0; }
static void dynamic(int w, int h, double dt, int changes) {
    OutScale last, o;
    double now = 0;
    g_settings.res_mode = RES_DYNAMIC;
    g_dyn = 1;
    g_last_t = g_dyn_cool_until = 0;
    g_dyn_good = 0;
    for (int up = 0; up <= 1; ++up) {
        int count = 0;
        for (int i = 0; i < 1200; ++i) {
            double before = g_dyn, cool = g_dyn_cool_until;
            now += up ? .016 : dt;
            output_scale(w, h, true, now, up ? 5 : -1, &o);
            if (before != g_dyn) {
                assert(now >= cool && g_dyn_cool_until > now);
                assert(g_dyn >= .5 && g_dyn <= 1);
                assert(up ? (o.sx > last.sx || o.sy > last.sy) : (o.sx < last.sx || o.sy < last.sy));
                ++count;
            } else assert(g_dyn_cool_until == cool);
            last = o;
        }
        assert(count == changes);
    }
}
int main(void) {
    static const int sizes[][2] = {{1280,720},{1366,768},{1600,900},{1920,1080},{2560,1440},{3840,2160}};
    static const int modes[] = {RES_MATCH, RES_Q75, RES_Q50, RES_Q25, 1, 2};
    for (int i = 0; i < 6; ++i)
        for (int m = 0; m < 6; ++m) {
            OutScale o;
            g_settings.res_mode = modes[m];
            output_scale(sizes[i][0], sizes[i][1], false, 0, -1, &o);
            if (o.sx != o.sy) return 1;
            printf("%d %d %.4f\n", sizes[i][1], m, o.sy);
        }
    dynamic(1920, 1080, .019, 3);  // 1.0 -> .8 -> .6 -> .4 and back
    dynamic(1280, 720, .025, 2);
    dynamic(640, 360, .025, 0);
    dynamic(2560, 1080, .019, 5);
    return 0;
}
'''


def scales(source, runtime, folder, name):
    """{screen height: [match, 75%, 50%, 25%, 1x, 2x]} from output_scale.c itself."""
    source = source.replace('#include "../hle.h"', '#define LOG(...) ((void)0)')
    source = source.replace('#include "../settings.h"', '#include "settings.h"\nSettings g_settings;')
    source = source.replace('#include "output_scale.h"', '#include "nvn/output_scale.h"')
    (folder/f'{name}.c').write_text(source + DRIVER, encoding='utf-8')
    exe = folder/f'{name}.exe'
    subprocess.run([*cc(), *TARGET_FLAGS, '-O1', '-UNDEBUG', '-I'+str(runtime), str(folder/f'{name}.c'),
                    '-lm', '-o', str(exe)], env=compiler_env(), check=True)
    env = {k: v for k, v in os.environ.items() if k not in ('LARECOMP_SCALE', 'LARECOMP_WIDE_TEST')}
    out = subprocess.run([str(exe)], env=env, check=True, capture_output=True, text=True, timeout=20).stdout
    table = {}
    for height, _, scale in re.findall(r'(\d+) (\d) ([\d.]+)', out):
        table.setdefault(int(height), []).append(float(scale))
    return table


@unittest.skipUnless(DEFAULT_COMPILER.is_file(), 'Native compiler required')
class PercentResolutionTests(unittest.TestCase):
    def test_percentages_are_close_and_the_rest_is_unchanged(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            runtime = prepare_host_sources(ROOT/'upstream/smm2recomp/recomp', folder/'host')
            source = (runtime/'nvn/output_scale.c').read_text(encoding='utf-8')
            self.assertEqual(source.count(percent_resolution.NEW), 1)
            now = scales(source, runtime, folder, 'now')
            before = scales(source.replace(percent_resolution.NEW, percent_resolution.OLD), runtime, folder,
                            'before')
        self.assertEqual({h: s[1:3] for h, s in now.items()},
                         {720: [0.5, 0.3], 768: [0.5, 0.4], 900: [0.6, 0.4], 1080: [0.7, 0.5], 1440: [1.0, 0.7],
                          2160: [1.5, 1.0]})
        self.assertEqual(before[1080][1:3], [0.6, 0.4])
        self.assertEqual(before[768][1:3], [0.4, 0.2])  # (what 0.8.1 drew)
        for height, row in now.items():
            with self.subTest(height=height):
                self.assertEqual([row[0], *row[4:]], [before[height][0], *before[height][4:]])
                self.assertGreater(row[0], row[1])  # a percentage never costs more than Match display
                self.assertGreater(row[1], row[2])
                self.assertGreater(row[2], row[3])
                for scale in row[1:4]:  # MK8's image and its scene keep whole pixels
                    for size in (1920, 1080, 1440, 810):
                        self.assertAlmostEqual(size * scale, round(size * scale), places=6)


if __name__ == '__main__':
    unittest.main()
