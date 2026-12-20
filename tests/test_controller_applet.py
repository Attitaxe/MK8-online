"""The controller support applet's end tells the game it is in focus again (MK8's frozen two-player screen).

The prepared am.c message queue (am_init_once, mk8_am_push_message) runs in a native harness with the kernel event
calls as stand-ins; the hook sits in the prepared ShowControllerSupport after its answer and can be turned off."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'toolchain'))
from host import prepare_host_sources
from native import DEFAULT_COMPILER, compiler_env
import controller_applet

HARNESS = r'''
#include <pthread.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#define RT_ON_RESET(name) static void name(void)
typedef struct KEvent { bool signaled; } KEvent;
pthread_mutex_t g_klock = PTHREAD_MUTEX_INITIALIZER;
static KEvent event;
static int created, signals;
static KEvent *kernel_create_event_pair(uint32_t *w, uint32_t *r) { *w = 1, *r = 2; created++; return &event; }
static void kernel_signal(KEvent *e) { e->signaled = true; signals++; }
/*QUEUE*/
int main(void) {
    mk8_am_push_message(15);  // (the applet ends before anything else asked: the boot message comes first)
    if (created != 1 || msg_count != 2 || msg_queue[0] != 15 || msg_queue[1] != 15 || !event.signaled || signals != 2) return 1;
    mk8_am_push_message(15);
    if (created != 1 || msg_count != 3 || signals != 3) return 2;
    for (int i = 0; i < 40; i++) mk8_am_push_message(15);  // (a full queue keeps its 16 and still signals)
    if (msg_count != 16 || signals != 43) return 3;
    am_reset();
    mk8_am_push_message(15);  // (a reboot starts over)
    if (created != 2 || msg_count != 2) return 4;
    return 0;
}
'''


class ControllerAppletTests(unittest.TestCase):
    def test_boundaries_are_checked(self):
        with tempfile.TemporaryDirectory() as folder:
            runtime = Path(folder)
            (runtime/'services').mkdir()
            (runtime/'hle').mkdir()
            (runtime/'services/am.c').write_text('int x;\n', encoding='utf-8')
            (runtime/'hle/input.c').write_text('int y;\n', encoding='utf-8')
            with self.assertRaises(ValueError):
                controller_applet.prepare(runtime)

    @unittest.skipUnless(DEFAULT_COMPILER.is_file(), 'Native compiler required')
    def test_applet_end_queues_focus_state_changed(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder)
            runtime = prepare_host_sources(ROOT/'upstream/smm2recomp/recomp', out/'host')
            hid = (runtime/'hle/input.c').read_text(encoding='utf-8')
            support = hid[hid.index('hid_show_controller_support) {'):]
            support = support[:support.index('\n}\n')]
            # after the answer is written and logged, before returning; MK8_NO_APPLET_FOCUS turns it off
            self.assertLess(support.index('player(s)'), support.index('mk8_am_push_message(15);'))
            self.assertLess(support.index('mk8_am_push_message(15);'), support.index('c->x[0] = cancelled || n < min'))
            self.assertIn('if (!getenv("MK8_NO_APPLET_FOCUS")) {', support)
            am = (runtime/'services/am.c').read_text(encoding='utf-8')
            queue = am[am.index('static uint32_t msg_event_r'):am.index('static uint32_t new_event(void) {')]
            harness = out/'harness.c'
            harness.write_text(HARNESS.replace('/*QUEUE*/', queue), encoding='utf-8')
            exe = out/'harness.exe'
            subprocess.run([str(DEFAULT_COMPILER), 'cc', '-target', 'x86_64-windows-gnu', '-O1', '-Wno-unused-variable',
                            '-Wno-unused-function', str(harness), '-o', str(exe)], env=compiler_env(), check=True,
                           capture_output=True)
            result = subprocess.run([str(exe)], capture_output=True, text=True, timeout=60)
            self.assertEqual(result.returncode, 0, result.stdout)

    @unittest.skipUnless(DEFAULT_COMPILER.is_file(), 'Native compiler required')
    def test_missing_players_cancel_without_publishing_a_successful_count(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder)
            runtime = prepare_host_sources(ROOT/'upstream/smm2recomp/recomp', out/'host')
            hid = (runtime/'hle/input.c').read_text(encoding='utf-8')
            start = hid.index('         hid_show_controller_support) {')
            body = hid[start:hid.index('\n}\n', start)].split('{', 1)[1]
            harness = r'''
#include <stdint.h>
#include <stdbool.h>
#include <stdlib.h>
#include <string.h>
#define LOG(...) ((void)0)
typedef struct { uint64_t x[32]; } Cpu;
static int players, focus, reported_min, reported_max, reported_players;
int input_players(void) { return players; }
static int prompts;
static bool cancel;
int mk8_controller_applet_wait(int min,int max,int live) { ++prompts; return cancel ? 0 : live; }
void mk8_controller_applet_result(int min, int max, int current) {
    reported_min=min; reported_max=max; reported_players=current;
}
void mk8_am_push_message(uint32_t message) { if (message == 15) focus++; }
void support(Cpu *c) { /*BODY*/ }
int main(void) {
    const int cases[][4] = {{1,2,2,0}, {2,2,2,2}, {4,2,2,2}, {2,3,4,0}, {1,1,1,1}};
    for (int i = 0; i < 5; i++) {
        uint8_t output[8]; memset(output, 0xa5, sizeof output);
        int8_t arg[2] = {cases[i][1], cases[i][2]};
        Cpu c = {.x = {(uintptr_t)output, (uintptr_t)arg}};
        c.x[30] = i == 0 ? 0x7000861060ull : 0x12345678ull;
        players = cases[i][0]; support(&c);
        if (prompts != 1) return 6;
        if (focus != i + 1) return 1;
        if (reported_min!=arg[0] || reported_max!=arg[1] || reported_players!=(players>arg[1] ? arg[1] : players)) return 5;
        if (!cases[i][3]) {
            if (c.x[0] != ((3101u << 9) | 202u)) return 2;
            for (int k = 0; k < 8; k++) if (output[k] != 0xa5) return 3;
        } else if (c.x[0] || output[0] != cases[i][3] || *(uint32_t *)(output + 4)) return 4;
    }
    uint8_t output[8]; memset(output,0xa5,sizeof output);
    int8_t arg[]={4,4};
    Cpu c={.x={(uintptr_t)output,(uintptr_t)arg}};
    c.x[30]=0x7000861060ull;
    cancel=true; players=4; support(&c);
    if(c.x[0]!=((3101u<<9)|202u) || reported_players || focus!=6) return 7;
    for(int k=0;k<8;k++) if(output[k]!=0xa5) return 8;
    return 0;
}
'''
            source = out/'support.c'
            source.write_text(harness.replace('/*BODY*/', body + '\n'), encoding='utf-8')
            exe = out/'support.exe'
            built = subprocess.run([str(DEFAULT_COMPILER), 'cc', '-target', 'x86_64-windows-gnu', '-O1',
                            str(source), '-o', str(exe)], env=compiler_env(), capture_output=True, text=True)
            self.assertEqual(built.returncode, 0, built.stderr)
            result = subprocess.run([str(exe)], capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr)

    @unittest.skipUnless(DEFAULT_COMPILER.is_file(), 'Native compiler required')
    def test_five_to_eight_players_choose_their_order_after_player_one(self):
        # Startup seats every controller, so the join prompt used to return at once and 5-8 players kept device order.
        source = (ROOT/'runtime/mk8/services/controller_applet_wait.inc').read_text(encoding='utf-8')
        state = source[:source.index('unsigned mk8_controller_join_players(void) {')]
        functions = []
        for declaration in ('int mk8_controller_applet_wait(int min, int max, int live) {', 'void mk8_edit_pump(void) {'):
            start = source.index(declaration)
            functions.append(source[start:source.index('\n}\n', start) + 3])
        harness = r'''
#include <assert.h>
#include <stdatomic.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "controller_edit.h"
#define EXTRA_PADS 7
#define LOG(...) ((void)0)
#define SDL_snprintf snprintf
#define SDL_max(a, b) ((a) > (b) ? (a) : (b))
typedef uint64_t Uint64;
typedef unsigned SDL_JoystickID;
enum { BIND_A, BIND_B };
static bool g_rt_unwind, mk8_title_focused = true, eight = true;
static struct { int rows, keyboard, listening; bool focused; SDL_JoystickID slots[1 + EXTRA_PADS][2]; } mk8_editor;
static SDL_JoystickID live[1 + EXTRA_PADS];
static unsigned mk8_live_seats(void) { unsigned m = 0; for (int i = 0; i <= EXTRA_PADS; i++) if (live[i]) m |= 1u << i; return m; }
static bool mk8_settings_shared_race(void) { return false; }
bool input_user_blocked(const void *e) { (void)e; return false; }
int mk8_eight_players(void) { return eight; }
void kernel_host_wait_begin(void) {}
void kernel_host_wait_end(void) {}
void menu_notice(const char *text, double seconds) { (void)text; (void)seconds; }
bool mk8_controller_join_visible(void) { return false; }
bool mk8_controller_layout_available(void) { return false; }
int mk8_steam_hidden_controllers(int seats) { (void)seats; return 0; }
static void mk8_applet_hold_inputs(void) {}
static uint64_t mk8_controller_p1_navigation(void) { return 0; }
static Uint64 p1_press, ticks;
static Uint64 mk8_applet_p1_buttons(void) { return p1_press; }
static Uint64 SDL_GetTicks(void) { return ticks; }
static void SDL_Delay(int ms);
/*STATE*/
// The editor's draft: SDL-thread commands, committed to the live seats only on Apply.
static enum Mk8EditState mail = MK8_EDIT_CLOSED;
static int pending_command = -1, pending_row, begins, clears, first_listen = -1, cleared_when_listening;
bool mk8_edit_command(enum Mk8EditCommand command, int row, int other) {
    (void)other;
    if (pending_command >= 0 && command != MK8_EDIT_CANCEL) return false;
    pending_command = command, pending_row = row, mail = MK8_EDIT_PENDING;
    return true;
}
enum Mk8EditState mk8_edit_view(uint16_t names[][80], unsigned capacity, int *row) { (void)names, (void)capacity, (void)row; return mail; }
static void mk8_edit_process(void) {
    int command = pending_command, row = pending_row;
    if (command < 0) return;
    pending_command = -1;
    mail = MK8_EDIT_READY;
    if (command == MK8_EDIT_BEGIN) {
        memset(&mk8_editor, 0, sizeof mk8_editor);
        mk8_editor.rows = row, mk8_editor.keyboard = mk8_editor.listening = -1, mk8_editor.focused = true;
        for (int i = 0; i < row; i++) mk8_editor.slots[i][0] = live[i];
        begins++;
    } else if (command == MK8_EDIT_CLEAR) {
        mk8_editor.slots[row][0] = mk8_editor.slots[row][1] = 0, mk8_editor.listening = -1;
        clears++;
    } else if (command == MK8_EDIT_ASSIGN) {
        if (first_listen < 0) {
            first_listen = row;
            for (int i = 1; i < mk8_editor.rows; i++) if (mk8_editor.slots[i][0]) cleared_when_listening = -1;
        }
        mk8_editor.listening = row, mail = MK8_EDIT_LISTEN;
    } else if (command == MK8_EDIT_APPLY) {
        for (int i = 0; i < mk8_editor.rows; i++) live[i] = mk8_editor.slots[i][0];
        mk8_editor.rows = 0, mail = MK8_EDIT_APPLIED;
    } else if (command == MK8_EDIT_CANCEL) mk8_editor.rows = 0, mail = MK8_EDIT_CLOSED;
}
/*FUNCTIONS*/
// The user: pads in this order press L + R, then P1 confirms (or P1 presses Back at the first prompt).
static const SDL_JoystickID *joins;
static int joined;
static bool cancel_at_prompt;
static void SDL_Delay(int ms) {
    ticks += ms;
    mk8_edit_pump();
    p1_press = 0;
    if (!mk8_editor.rows || mail == MK8_EDIT_PENDING) return;
    int row = mk8_editor.listening;
    if (cancel_at_prompt && row >= 0) { p1_press = 1ull << BIND_B; return; }
    if (row >= 0 && joins[joined]) {
        assert(row > 0);  // P1 is kept
        for (int i = 0; i < mk8_editor.rows; i++) assert(mk8_editor.slots[i][0] != joins[joined]);
        mk8_editor.slots[row][0] = joins[joined++], mk8_editor.listening = -1, mail = MK8_EDIT_READY;
    } else if (row < 0 && !joins[joined]) p1_press = 1ull << BIND_A;
}
static int ask(int players, const SDL_JoystickID *order, bool cancel) {
    joins = order, joined = 0, cancel_at_prompt = cancel, first_listen = -1, cleared_when_listening = 1;
    int result = mk8_controller_applet_wait(players, players, players);
    for (int i = 0; i < 200 && mk8_editor.rows; i++) SDL_Delay(16);  // the editor closes after the guest returns
    return result;
}
int main(void) {
    const SDL_JoystickID boot[] = {4, 1, 2, 3, 5, 6, 7, 8}, order[] = {8, 7, 6, 5, 3, 2, 1, 0}, none[] = {0};
    memcpy(live, boot, sizeof live);
    mk8_title_visit = 1;
    // 8 players, all seated by startup: the prompt opens with P1 kept and seats 2-8 cleared.
    assert(ask(8, order, false) == 8);
    assert(begins == 1 && clears == 7 && first_listen == 1 && cleared_when_listening == 1);
    const SDL_JoystickID chosen[] = {4, 8, 7, 6, 5, 3, 2, 1};
    assert(!memcmp(live, chosen, sizeof live));
    // Back to character select in the same title visit: no second prompt.
    assert(ask(8, none, false) == 8 && begins == 1);
    // A new title visit asks again; cancelling keeps the confirmed seats and asks once more next time.
    mk8_title_visit = 2;
    assert(ask(8, order, true) == 0 && begins == 2 && clears == 14);
    assert(!memcmp(live, chosen, sizeof live));
    const SDL_JoystickID five[] = {2, 3, 1, 5, 0};
    assert(ask(5, five, false) == 5 && begins == 3 && clears == 18 && first_listen == 1);
    const SDL_JoystickID after[] = {4, 2, 3, 1, 5, 3, 2, 1};
    assert(!memcmp(live, after, sizeof live));
    // 2-4 players and the 4-player mode keep returning at once when every seat is filled.
    assert(ask(4, none, false) == 4 && begins == 3);
    eight = false;
    mk8_title_visit = 3;
    assert(ask(6, none, false) == 6 && begins == 3);
    // The LAN P2 registration clears row 1 only, even when the request asks for more seats.
    eight = true;
    mk8_title_visit = 4;
    mk8_lan_enrolling = true;
    const SDL_JoystickID lan[] = {9, 0};
    assert(ask(6, lan, false) == 6 && begins == 4 && clears == 19 && first_listen == 1);
    const SDL_JoystickID enrolled[] = {4, 9, 3, 1, 5, 3, 2, 1};
    assert(!memcmp(live, enrolled, sizeof live));
    mk8_lan_enrolling = false;
    puts("ok");
    return 0;
}
'''
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder)
            source = out/'order.c'
            source.write_text(harness.replace('/*STATE*/', state).replace('/*FUNCTIONS*/', '\n'.join(functions)),
                              encoding='utf-8')
            exe = out/'order.exe'
            built = subprocess.run([str(DEFAULT_COMPILER), 'cc', '-target', 'x86_64-windows-gnu', '-O1', '-UNDEBUG',
                                    '-I', str(ROOT/'runtime/mk8/support'), str(source), '-o', str(exe)],
                                   env=compiler_env(), capture_output=True, text=True)
            self.assertEqual(built.returncode, 0, built.stderr[-3000:])
            result = subprocess.run([str(exe)], capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn('ok', result.stdout)


if __name__ == '__main__':
    unittest.main()
