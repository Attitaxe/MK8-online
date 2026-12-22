"""Exercise submission changes between command lists in a single process."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'toolchain'))
import chunk_submit
from native import DEFAULT_COMPILER, TARGET_FLAGS, cc, compiler_env


@unittest.skipUnless(DEFAULT_COMPILER.is_file(), 'Native compiler required')
class ChunkSubmitTests(unittest.TestCase):
    def test_menu_race_transition_and_manual_limits(self):
        with tempfile.TemporaryDirectory() as folder:
            src, exe = Path(folder)/'chunk.c', Path(folder)/'chunk.exe'
            src.write_text('''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#define LOG(...) ((void)0)
static uint64_t mk8_vc_item;
static bool mk8r_split_requested;
static unsigned players, full, submits;
unsigned mk8_settings_race_players(void) { return players; }
int mk8_split_screen_60fps_enabled(void) { return full; }
void renderer_submit(void) { ++submits; }
''' + chunk_submit.HELPER + '''
int main(int argc, char **argv) {
    int forced = atoi(argv[1]);
    uint64_t last = 0;
    const struct { int seats, enabled, size; } states[] = {
        {0,1,0}, {1,1,0}, {2,1,0}, {4,0,0}, {3,1,300}, {4,1,300},
        {0,1,0}, {4,1,300}, {4,0,0}, {5,1,0}, {8,1,0}
    };
    for (unsigned i = 0; i < sizeof states / sizeof states[0]; ++i) {
        players = states[i].seats;
        full = states[i].enabled;
        int want = forced >= 0 ? forced : states[i].size;
        mk8_chunk_begin();
        assert(mk8_chunk_size == want);
        assert(mk8r_split_requested == (players >= 2 && !want));
        if (want) {
            assert(mk8_vc_item > last);
            last = mk8_vc_item;
        } else assert(!mk8_vc_item);
        unsigned before = submits;
        for (int j = 1; j < (want ? want : 600); ++j) mk8_chunk_drawn();
        assert(submits == before);
        mk8_chunk_drawn();
        assert(submits == before + (want != 0));
        if (players == 4 && full && forced < 0) mk8_chunk_drawn();  // A partial batch must not survive the menu.
    }
}
''', encoding='utf-8')
            subprocess.run([*cc(), *TARGET_FLAGS, '-UNDEBUG', src, '-o', exe], env=compiler_env(), check=True)
            env = {k: v for k, v in os.environ.items() if k not in ('MK8_SUBMIT_DRAWS', 'MK8_EIGHT_PLAYERS')}
            for eight, limit, want in [('0', None, -1), ('1', None, 300), ('1', '0', 0), ('0', '600', 600)]:
                with self.subTest(eight=eight, limit=limit):
                    values = dict(env, MK8_EIGHT_PLAYERS=eight)
                    if limit is not None:
                        values['MK8_SUBMIT_DRAWS'] = limit
                    subprocess.run([exe, str(want)], env=values, check=True, timeout=10)
