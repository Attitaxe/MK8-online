"""Turn [inputcap] log lines (toolchain/input_capture.py) into LARECOMP_INPUT.

Usage: input-capture.py game.log [--id 0] [--chunk 119]
Prints one LARECOMP_INPUT string: frame:NAME:len tokens for every maximal run
of each button/stick state. Buttons follow the script's names[] table order
(BTN_A=0 .. BTN_DOWN=15); direction bits 16-23 are derived at runtime and
never emitted. Sticks become STICK_<deg> (15-degree steps, full magnitude —
replay always pushes full tilt; with smart steering this is faithful, without
it partial-tilt lines are approximate) or RSTICK_<DIR> for the right stick.

Long button holds are split into <=119-frame chunks with a 1-frame release:
aHeld-A never leaves the first race's standings without the release (see
test-race.py), and the gap is invisible in-race.
"""

import math
import re
import sys
from pathlib import Path

NAMES = [
    "A",
    "B",
    "X",
    "Y",
    "LSTICK",
    "RSTICK",
    "L",
    "R",
    "ZL",
    "ZR",
    "PLUS",
    "MINUS",
    "LEFT",
    "UP",
    "RIGHT",
    "DOWN",
]

LINE = re.compile(
    r"\[inputcap\] frame (\d+) sampling \d+ buttons (0x[0-9a-fA-F]+)"
    r" lx (-?\d+) ly (-?\d+) rx (-?\d+) ry (-?\d+)"
)

THRESH = 16000


def stick_token(lx, ly):
    if abs(lx) < THRESH and abs(ly) < THRESH:
        return None
    deg = int(round(math.degrees(math.atan2(ly, lx)) / 15.0) * 15) % 360
    return f"STICK_{deg}"


def rstick_token(rx, ry):
    if abs(rx) < THRESH and abs(ry) < THRESH:
        return None
    if abs(rx) >= abs(ry):
        return "RSTICK_RIGHT" if rx > 0 else "RSTICK_LEFT"
    return "RSTICK_UP" if ry > 0 else "RSTICK_DOWN"


def tokens_for(mask, lx, ly, rx, ry):
    out = [NAMES[i] for i in range(16) if mask & (1 << i)]
    t = stick_token(lx, ly)
    if t:
        out.append(t)
    t = rstick_token(rx, ry)
    if t:
        out.append(t)
    return out


def capture_to_input(text, chunk=119):
    states = {}
    for m in LINE.finditer(text):
        frame = int(m.group(1))
        mask = int(m.group(2), 16)
        lx, ly, rx, ry = (int(m.group(i)) for i in range(3, 7))
        states[frame] = tokens_for(mask, lx, ly, rx, ry)
    if not states:
        raise ValueError("no [inputcap] lines found")
    frames = sorted(states)
    if frames[0] > 0:
        frames = [0] + frames
        states[0] = []
    # carry state forward; find maximal runs per token
    runs = {}  # token -> [start, last]
    open_runs = {}
    prev = []
    for f in range(frames[0], frames[-1] + 1):
        cur = states.get(f, prev)
        for tok in cur:
            if tok not in open_runs:
                open_runs[tok] = f
        for tok in list(open_runs):
            if tok not in cur:
                runs.setdefault(tok, []).append((open_runs.pop(tok), f - 1))
        prev = cur
    for tok, start in open_runs.items():
        runs.setdefault(tok, []).append((start, frames[-1]))
    parts = []
    for tok in sorted(runs, key=lambda t: (min(s for s, _ in runs[t]), t)):
        for start, end in runs[tok]:
            if tok in NAMES:
                s = start
                while s <= end:
                    e = min(s + chunk - 1, end)
                    parts.append((s, f"{s}:{tok}:{e - s + 1}"))
                    s = e + 2  # 1-frame release between chunks
            else:
                parts.append((start, f"{start}:{tok}:{end - start + 1}"))
    return ",".join(p for _, p in sorted(parts))


def main(argv):
    chunk = 119
    args = [a for a in argv if not a.startswith("--chunk")]
    for a in argv:
        if a.startswith("--chunk="):
            chunk = int(a.split("=", 1)[1])
    if len(args) != 2:
        print(__doc__.strip().splitlines()[0], file=sys.stderr)
        print("usage: input-capture.py game.log [--chunk=119]", file=sys.stderr)
        return 2
    print(
        capture_to_input(
            Path(args[1]).read_text(encoding="utf-8", errors="replace"), chunk
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
