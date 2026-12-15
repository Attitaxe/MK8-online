"""Turn [inputcap] log lines (toolchain/input_capture.py) into LARECOMP_INPUT.

Usage: input-capture.py game.log [--chunk 119]
Prints one LARECOMP_INPUT string: frame:NAME:len tokens for every maximal run
of each button/stick state. Buttons follow the script's names[] table order
(BTN_A=0 .. BTN_DOWN=15); direction bits 16-23 are derived at runtime and
never emitted. Sticks become STICK_<deg> (15-degree steps, full magnitude —
replay always pushes full tilt; with smart steering this is faithful, without
it partial-tilt lines are approximate) or RSTICK_<DIR> for the right stick.

Long button holds are split into <=119-frame chunks with a 1-frame release:
Held A never leaves the first race's standings without the release (see
test-race.py), and the gap is invisible in-race.
"""

import argparse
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
    r"\[inputcap\] frame (\d+) sampling \d+ buttons (0|0[xX][0-9a-fA-F]+)"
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
    if chunk < 1:
        raise ValueError("chunk must be positive")
    states = {}
    for m in LINE.finditer(text):
        frame = int(m.group(1))
        mask = int(m.group(2), 16)
        lx, ly, rx, ry = (int(m.group(i)) for i in range(3, 7))
        states[frame] = tokens_for(mask, lx, ly, rx, ry)
    if not states:
        raise ValueError("no [inputcap] lines found")
    # A state persists until the next change, including a zero-mask release.
    runs = {}
    open_runs = {}
    for f, cur in sorted(states.items()):
        for tok in cur:
            if tok not in open_runs:
                open_runs[tok] = f
        for tok in list(open_runs):
            if tok not in cur:
                runs.setdefault(tok, []).append((open_runs.pop(tok), f - 1))
    for tok, start in open_runs.items():
        runs.setdefault(tok, []).append((start, f))
    parts = []
    remaining = 16384  # hle/input.c reserves one byte for the terminating NUL.

    def emit(start, token, duration):
        nonlocal remaining
        entry = f"{start}:{token}:{duration}"
        remaining -= len(entry) + 1
        if remaining < 0:
            raise ValueError("Replay exceeds the runtime input buffer. Select a shorter capture.")
        parts.append((start, entry))

    for tok, intervals in runs.items():
        for start, end in intervals:
            if tok in NAMES:
                s = start
                while s <= end:
                    e = min(s + chunk - 1, end)
                    emit(s, tok, e - s + 1)
                    s = e + 2  # 1-frame release between chunks
            else:
                emit(start, tok, end - start + 1)
    return ",".join(p for _, p in sorted(parts))


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    parser.add_argument("--chunk", type=int, default=119)
    args = parser.parse_args(argv[1:])
    try:
        print(capture_to_input(args.log.read_text(encoding="utf-8", errors="replace"), args.chunk))
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main(sys.argv)
