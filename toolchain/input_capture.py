"""Capture real controller inputs for deterministic replay (opt-in).

test-race.py replays fixed frame-indexed inputs (LARECOMP_INPUT), but the
script was hand-tuned and desyncs when boot timing shifts (fast boots select
2P). The robust fix: let the user drive once, capture every input state change
with the exact script clock, and replay the capture verbatim.

- Gate: LARECOMP_LOG_INPUT=1 (capture runs only; zero cost otherwise — one
  getenv, same as the neighboring line).
- Emits `[inputcap] frame <vk_frame_counter> sampling <n> buttons <mask>
  lx <x> ly <y> rx <x> ry <y>` on every state change of P1 (id 0).
  vk_frame_counter() is the same counter input_frame() feeds the LARECOMP_INPUT
  matcher with (device.c: total_frames/g_frame_counter), so replay aligns.
- Bits 0-15 are buttons in BTN_* order (matches the script's names[] table);
  bits 16-23 are stick directions derived from the sticks at runtime — the
  converter re-emits stick tokens, never raw direction bits.
- scripts/input-capture.py turns the log into a LARECOMP_INPUT string.
Must run after controller_discovery (same file, disjoint region).
"""

ANCHOR = """    static uint64_t last_b;
    if (b != last_b && getenv("LARECOMP_INPUT")) LOG("[input] id %#x buttons %#llx (sampling %lld, lr %llx)\\n", id, (unsigned long long)b, (long long)sampling, c->x[30]);
    last_b = b;"""

NEW = """    static uint64_t last_b;
    if (b != last_b && getenv("LARECOMP_INPUT")) LOG("[input] id %#x buttons %#llx (sampling %lld, lr %llx)\\n", id, (unsigned long long)b, (long long)sampling, c->x[30]);
    last_b = b;
    if (getenv("LARECOMP_LOG_INPUT") && id == 0) {  // MK8 (toolchain/input_capture.py): capture P1 for replay
        static uint64_t cap_b = ~(uint64_t)0;
        static int32_t cap_lx, cap_ly, cap_rx, cap_ry;
        static bool cap_init;
        if (!cap_init || b != cap_b || lx != cap_lx || ly != cap_ly || rx != cap_rx || ry != cap_ry) {
            cap_init = true; cap_b = b; cap_lx = lx; cap_ly = ly; cap_rx = rx; cap_ry = ry;
            extern uint64_t vk_frame_counter(void);
            LOG("[inputcap] frame %lld sampling %lld buttons 0x%llx lx %d ly %d rx %d ry %d\\n",
                (long long)vk_frame_counter(), (long long)sampling, (unsigned long long)b, lx, ly, rx, ry);
        }
    }"""


def replace(text, old, new, what):
    if text.count(old) != 1:
        raise ValueError("Input capture boundary changed: " + what)
    return text.replace(old, new, 1)


def prepare(runtime):
    from pathlib import Path

    path = Path(runtime) / "hle/input.c"
    text = path.read_text(encoding="utf-8")
    if "toolchain/input_capture.py" in text:
        return
    norm = text.replace("\r\n", "\n")
    norm = replace(norm, ANCHOR, NEW, "capture log")
    path.write_text(norm, encoding="utf-8")
