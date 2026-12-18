"""Graphics presets in Settings > Video: they fill in existing options and never touch resolution or display."""
import json
import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]


class GraphicsPresetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch(headless=True)

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="mk8-graphics-preset-")
        self.addCleanup(temporary.cleanup)
        folder = Path(temporary.name) / "data"
        env = dict(os.environ, MK8_STARTUP_NOTICE="0",
                   MK8_LATENCY_INFINITY="127.0.0.1:9", MK8_LATENCY_RUSTENDO="127.0.0.1:9")
        process = subprocess.Popen(
            [os.environ.get("MK8_LAUNCHER_EXE", str(ROOT / "target/release/Launcher.exe")),
             "--headless", "--data-dir", str(folder)], env=env,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
        self.addCleanup(process.wait, timeout=10)
        self.addCleanup(process.terminate)
        deadline = time.monotonic() + 15
        while not (folder / "launcher.json").exists():
            self.assertIsNone(process.poll())
            self.assertLess(time.monotonic(), deadline)
            time.sleep(0.05)
        self.url = json.loads((folder / "launcher.json").read_text())["url"]
        self.page = self.browser.new_page(locale="en-US")
        self.addCleanup(self.page.close)
        self.page.goto(self.url + "/#settings")

    def value(self, key):
        return self.page.evaluate(
            "(key) => { const i = document.querySelector(`[data-key=\"${key}\"]`);"
            " return i.type === 'checkbox' ? (i.checked ? '1' : '0') : i.value; }", key)

    def test_presets_fill_in_the_video_options_and_keep_the_resolution(self):
        page = self.page
        preset = page.locator("#graphics-preset")
        expect(preset).to_have_value("original")
        expect(page.locator(".graphics-preset")).to_contain_text("Graphics quality")
        resolution, display = self.value("resolution"), self.value("fullscreen")

        preset.select_option("light")
        self.assertEqual([self.value(k) for k in ("bloom", "antialias", "anisotropy", "frame_skipping")],
                         ["0", "off", "0", "1"])
        preset.select_option("medium")
        self.assertEqual([self.value(k) for k in ("bloom", "frame_skipping")], ["1", "1"])
        self.assertEqual((self.value("resolution"), self.value("fullscreen")), (resolution, display))

        # Changing an option by hand shows which preset it now matches, or Custom.
        page.locator('[data-key="bloom"]').uncheck()
        expect(preset).to_have_value("light")
        page.locator('[data-key="antialias"]').select_option("smaa")
        expect(preset).to_have_value("custom")
        preset.select_option("original")
        self.assertEqual([self.value(k) for k in ("bloom", "antialias", "anisotropy", "frame_skipping")],
                         ["1", "off", "0", "0"])


if __name__ == "__main__":
    unittest.main()
