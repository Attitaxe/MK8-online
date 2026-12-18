"""Native speaker routing and stereo fallback without a physical surround device."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "toolchain"))
from audio_output import prepare_audio
from native import DEFAULT_COMPILER, cc, compiler_env


class AudioOutputTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = (ROOT / "upstream/smm2recomp/recomp/runtime/services/audio.c").read_text(encoding="utf-8")
        cls.prepared = prepare_audio(cls.source)

    def test_original_stereo_and_direct_output_are_preserved(self):
        for signature in ("void render_frame(", "void *renderer_tick(", "void renderer_open_output(",
                          "void wav_header(", "void *audout_thread(", "void audio_out("):
            with self.subTest(signature=signature):
                start = self.source.index("static " + signature)
                original = self.source[start:self.source.index("\n}", start) + 2]
                original = original.replace(
                    "SDL_OpenAudioDeviceStream(SDL_AUDIO_DEVICE_DEFAULT_PLAYBACK, &spec, NULL, NULL)",
                    "mk8_open_output(&spec)")
                self.assertIn(original, self.prepared)

    @unittest.skipUnless(DEFAULT_COMPILER.is_file(), "Native compiler required")
    def test_channel_routing_and_fallback(self):
        with tempfile.TemporaryDirectory() as folder:
            exe = Path(folder) / "audio.exe"
            start = self.prepared.index("static void renderer_open_output(")
            end = self.prepared.index("static void audio_renderer(", start)
            (Path(folder) / "prepared_open.h").write_text(self.prepared[start:end], encoding="utf-8")
            subprocess.run([*cc(), "-I", folder, "-O1", "-UNDEBUG", ROOT / "tests/native_audio_output.c", "-o", exe],
                           env=compiler_env(), check=True)
            result = subprocess.check_output([exe], text=True)
            self.assertIn("sink_input=[0,1,4,5,2,3]", result)
            self.assertIn("peak FL/FR/FC/LFE/BL/BR=[16384.000", result)
