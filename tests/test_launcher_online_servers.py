"""The two online servers: the startup notice, the suggested server (server_latency.rs) and the paused community vote."""
import json
import os
import socket
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]


class OnlineServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch(headless=True)

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="mk8-online-ui-")
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        # Infinity "answers" here; Rustendo's stand-in port is closed, so only Infinity is measured.
        self.server = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(self.server.close)
        closed = socket.create_server(("127.0.0.1", 0))
        self.closed = f"127.0.0.1:{closed.getsockname()[1]}"
        closed.close()

    def launcher(self, notice=False):
        folder = self.folder / "data"
        env = dict(os.environ, MK8_STARTUP_NOTICE="1" if notice else "0",
                   MK8_LATENCY_INFINITY=f"127.0.0.1:{self.server.getsockname()[1]}",
                   MK8_LATENCY_RUSTENDO=self.closed)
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
        page = self.browser.new_page(locale="en-US")
        self.addCleanup(page.close)
        page.goto(self.url)
        return page

    def test_a_new_version_opens_with_the_two_servers_and_the_suggestion(self):
        page = self.launcher(notice=True)
        notice = page.locator("#online-notice")
        expect(notice).to_be_visible()
        expect(notice.locator("h2")).to_have_text("Online play with two servers")
        expect(notice).to_contain_text("Official server in São Paulo, Brazil: lower latency for South America.")
        expect(notice).to_contain_text("Server in Germany: lower latency for Europe")
        expect(notice).not_to_contain_text("vote")
        advice = page.locator("#online-notice-advice")
        expect(advice).to_contain_text("From your connection, only Infinity answered.", timeout=20000)
        expect(advice).to_contain_text("Infinity should work better for you.")
        expect(advice).to_contain_text("You can use both.")
        page.locator("#online-notice-online").click()
        expect(notice).to_be_hidden()
        # Seen in the notice: no notification about the same suggestion.
        expect(page.locator("#notice-popup")).to_be_hidden()
        expect(page.locator("#server-advice")).to_contain_text("Recommended server")
        saved = json.loads((self.folder / "data/server-advice.json").read_text())
        self.assertEqual(saved["advised"], "infinity")

    def test_the_suggestion_is_a_notification_once_and_blocks_nothing(self):
        page = self.launcher()
        expect(page.locator("#notice")).to_have_text(
            "Recommended server for your connection: Infinity. You can use both; see the Online tab.", timeout=20000)
        page.locator('[data-tab="session"]').click()
        expect(page.locator("#server-advice")).to_contain_text("Infinity should work better for you.")
        # Both servers stay available; Infinity without BETA, Rustendo experimental.
        expect(page.locator("#online-infinity")).to_be_enabled()
        expect(page.locator("#online-rustendo")).to_be_enabled()
        expect(page.locator("#online-infinity .service-badge")).to_have_count(0)
        expect(page.locator("#online-rustendo .service-badge")).to_have_text("Experimental")
        page.locator("#online-rustendo").click()
        expect(page.locator("#online-rustendo-panel")).to_contain_text("Rustendo is still experimental")
        # The community vote is paused: nothing of it on the page.
        self.assertEqual(page.locator("#vote-dialog, #vote-open, .vote-banner").count(), 0)
        # Not again at the next start for the same suggestion.
        page.reload()
        page.wait_for_timeout(1500)
        expect(page.locator("#notice-popup")).to_be_hidden()


if __name__ == "__main__":
    unittest.main()
