"""Capture real P1 inputs and convert them back to LARECOMP_INPUT."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "toolchain"))
from host import prepare_host_sources
import input_capture
import importlib.util

SPEC = importlib.util.spec_from_file_location(
    "input_capture_cli", ROOT / "scripts/input-capture.py"
)
CLI = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CLI)


class InputCaptureTests(unittest.TestCase):
    def test_boundaries_are_checked(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "hle/input.c"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("int x;\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                input_capture.prepare(Path(folder))

    def test_full_chain_applies_once(self):
        with tempfile.TemporaryDirectory() as folder:
            runtime = prepare_host_sources(
                ROOT / "upstream/smm2recomp/recomp", Path(folder) / "host"
            )
            text = (runtime / "hle/input.c").read_text(encoding="utf-8")
            self.assertIn("toolchain/input_capture.py", text)
            self.assertIn("[inputcap]", text)
            self.assertIn("LARECOMP_LOG_INPUT", text)
            self.assertIn("vk_frame_counter", text)
            input_capture.prepare(runtime)
            self.assertEqual(
                text,
                (runtime / "hle/input.c").read_text(encoding="utf-8"),
            )

    def test_buttons_become_runs(self):
        log = (
            "[inputcap] frame 10 sampling 11 buttons 0x0 lx 0 ly 0 rx 0 ry 0\n"
            "[inputcap] frame 20 sampling 25 buttons 0x1 lx 0 ly 0 rx 0 ry 0\n"
            "[inputcap] frame 30 sampling 33 buttons 0x0 lx 0 ly 0 rx 0 ry 0\n"
        )
        self.assertEqual(CLI.capture_to_input(log), "20:A:10")

    def test_zero_mask_ends_a_press_before_another_button(self):
        log = "".join(f"[inputcap] frame {f} sampling {f} buttons {mask} lx 0 ly 0 rx 0 ry 0\n"
                      for f, mask in [(1, "0x1"), (2, "0"), (10, "0x2")])
        self.assertEqual(CLI.capture_to_input(log), "1:A:1,10:B:1")
        for chunk in (0, -1):
            with self.assertRaisesRegex(ValueError, "positive"):
                CLI.capture_to_input(log, chunk)

    def test_stick_directions_ignored_as_bits(self):
        # bit 17 (ly > 16000) rides along but must not leak into the script
        log = (
            "[inputcap] frame 5 sampling 6 buttons 0x20000 lx 0 ly 32767 rx 0 ry 0\n"
            "[inputcap] frame 9 sampling 10 buttons 0x0 lx 0 ly 0 rx 0 ry 0\n"
        )
        self.assertEqual(CLI.capture_to_input(log), "5:STICK_90:4")

    def test_long_holds_are_chunked(self):
        log = (
            "[inputcap] frame 0 sampling 0 buttons 0x0 lx 0 ly 0 rx 0 ry 0\n"
            "[inputcap] frame 1 sampling 1 buttons 0x1 lx 0 ly 0 rx 0 ry 0\n"
            "[inputcap] frame 300 sampling 300 buttons 0x1 lx 0 ly 0 rx 0 ry 0\n"
            "[inputcap] frame 301 sampling 301 buttons 0x0 lx 0 ly 0 rx 0 ry 0\n"
        )
        out = CLI.capture_to_input(log)
        self.assertIn("1:A:119", out)
        self.assertIn("121:A:119", out)
        self.assertNotIn("1:A:300", out)

    def test_rejects_replays_the_runtime_would_truncate(self):
        log = ("[inputcap] frame 0 sampling 1 buttons 0x1 lx 0 ly 0 rx 0 ry 0\n"
               "[inputcap] frame 1000000 sampling 2 buttons 0 lx 0 ly 0 rx 0 ry 0\n")
        with self.assertRaisesRegex(ValueError, "input buffer"):
            CLI.capture_to_input(log)

    def test_no_lines_raises(self):
        with self.assertRaises(ValueError):
            CLI.capture_to_input("nothing here\n")


if __name__ == "__main__":
    unittest.main()
