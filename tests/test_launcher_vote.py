"""The community vote on the default online server: the Online tab's banner, the ballot and its delivery."""
import json
import os
import subprocess
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]


class FakeBot(ThreadingHTTPServer):
    """The community bot's vote address."""

    def __init__(self):
        self.votes = []

        class Handler(BaseHTTPRequestHandler):
            def do_POST(handler):
                length = int(handler.headers.get("Content-Length", 0))
                self.votes.append((handler.path, json.loads(handler.rfile.read(length))))
                handler.send_response(204)
                handler.end_headers()

            def log_message(self, *args):
                pass

        super().__init__(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server_address[1]}/v1/vote"


class VoteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch(headless=True)

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="mk8-vote-ui-")
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        self.bot = FakeBot()
        threading.Thread(target=self.bot.serve_forever, daemon=True).start()
        self.addCleanup(self.bot.server_close)
        self.addCleanup(self.bot.shutdown)

    def launcher(self, played=None, notice=False):
        folder = self.folder / "data"
        if played:
            # What the launcher keeps after online games (community_vote.rs).
            folder.mkdir(parents=True)
            (folder / "community-vote.json").write_text(json.dumps({"played": played}))
        env = dict(os.environ, MK8_VOTE_URL=self.bot.url, MK8_STARTUP_NOTICE="1" if notice else "0")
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
        page = self.browser.new_page(locale="en-US", timezone_id="Europe/Berlin")
        self.addCleanup(page.close)
        page.goto(self.url)
        if not notice:
            page.locator('[data-tab="session"]').click()
        return page

    def test_a_new_version_opens_with_the_online_test_notice(self):
        page = self.launcher(notice=True)
        notice = page.locator("#online-notice")
        expect(notice).to_be_visible()
        expect(notice.locator("h2")).to_contain_text("Online play is being tested")
        expect(notice).to_contain_text("Official server in São Paulo, Brazil: lower latency for South America.")
        expect(notice).to_contain_text("Server in Germany: lower latency for Europe")
        expect(notice).to_contain_text("Start offline")
        page.locator("#online-notice-online").click()
        expect(notice).to_be_hidden()
        expect(page.locator(".vote-banner")).to_be_visible()
        # Seen for this version: not again at the next start.
        page.wait_for_function("api('vote').then(v => !v.notice)")
        page.reload()
        page.wait_for_timeout(800)
        expect(notice).to_be_hidden()

    def test_a_player_who_never_played_online_cannot_vote_yet(self):
        page = self.launcher()
        expect(page.locator(".vote-banner")).to_contain_text("Community vote")
        page.locator("#vote-open").click()
        dialog = page.locator("#vote-dialog")
        expect(dialog).to_be_visible()
        expect(dialog.locator("h2")).to_have_text("Vote: which server should be MK8-Online's default?")
        expect(dialog).to_contain_text("Official server in São Paulo, Brazil (South America).")
        expect(dialog).to_contain_text("Server in Falkenstein, Germany (Europe).")
        expect(page.locator("#vote-locked")).to_be_visible()
        expect(page.locator("#vote-region")).to_be_disabled()
        expect(page.locator("#vote-submit")).to_be_hidden()
        page.locator("#vote-go-online").click()
        expect(dialog).to_be_hidden()
        self.assertEqual(self.bot.votes, [])

    def test_a_vote_with_feedback_reaches_the_bot(self):
        page = self.launcher(played={"rustendo": 2})
        page.locator("#vote-open").click()
        expect(page.locator("#vote-locked")).to_be_hidden()
        # Only the server played on can be rated; the region comes from the time zone.
        expect(page.locator("#vote-rating-infinity-field")).to_be_hidden()
        expect(page.locator("#vote-rating-rustendo-field")).to_be_visible()
        expect(page.locator("#vote-region")).to_have_value("eu")
        page.locator('input[name="vote-server"][value="both"]').check()
        page.locator("#vote-rating-rustendo").select_option("4")
        page.locator("#vote-feedback").fill("Rooms were quick; one disconnect.")
        page.locator("#vote-submit").click()
        expect(page.locator("#vote-dialog")).to_be_hidden()
        expect(page.locator("#vote-banner-state")).to_have_text("Vote sent.")
        expect(page.locator("#vote-open")).to_have_text("Change vote")
        self.assertEqual(len(self.bot.votes), 1)
        path, vote = self.bot.votes[0]
        self.assertEqual(path, "/v1/vote")
        self.assertEqual((vote["server"], vote["region"], vote["language"]), ("both", "eu", "en"))
        self.assertEqual(vote["ratings"], {"infinity": None, "rustendo": 4})
        self.assertEqual(vote["played"], {"infinity": 0, "rustendo": 2})
        self.assertEqual(vote["feedback"], "Rooms were quick; one disconnect.")
        self.assertEqual(len(vote["voter"]), 64)
        saved = json.loads((self.folder / "data/community-vote.json").read_text())
        self.assertNotIn(saved["install_id"], json.dumps(vote))


if __name__ == "__main__":
    unittest.main()
