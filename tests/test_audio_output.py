"""Native speaker routing and stereo fallback without a physical surround device."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "toolchain"))
from native import DEFAULT_COMPILER, cc, compiler_env


class AudioOutputTests(unittest.TestCase):
    @unittest.skipUnless(DEFAULT_COMPILER.is_file(), "Native compiler required")
    def test_channel_routing_and_fallback(self):
        with tempfile.TemporaryDirectory() as folder:
            exe = Path(folder) / "audio.exe"
            subprocess.run([*cc(), "-O1", "-UNDEBUG", ROOT / "tests/native_audio_output.c", "-o", exe],
                           env=compiler_env(), check=True)
            result = subprocess.check_output([exe], text=True)
            self.assertIn("sink_input=[0,1,4,5,2,3]", result)
            self.assertIn("peak FL/FR/FC/LFE/BL/BR=[16384.000", result)
