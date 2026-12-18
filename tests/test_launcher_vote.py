"""The community vote on the default online server: the Online tab's banner and the dialog that leads to the Discord poll."""
import json
import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]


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

    def launcher(self, played=None, notice=False):
        folder = self.folder / "data"
        if played:
            # What the launcher keeps after online games (community_vote.rs).
            folder.mkdir(parents=True)
            (folder / "community-vote.json").write_text(json.dumps({"played": played}))
        env = dict(os.environ, MK8_STARTUP_NOTICE="1" if notice else "0")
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

    def test_the_vote_explains_both_servers_and_leads_to_the_discord_poll(self):
        page = self.launcher(played={"rustendo": 2})
        # (the web preview opens links in a new tab; keep the test off the network)
        page.evaluate("window.opened = []; window.open = (url) => { if (String(url).includes('discord')) window.opened.push(url); }")
        expect(page.locator(".vote-banner")).to_contain_text("Community vote")
        page.locator("#vote-open").click()
        dialog = page.locator("#vote-dialog")
        expect(dialog).to_be_visible()
        expect(dialog.locator("h2")).to_have_text("Vote: which server should be MK8-Online's default?")
        expect(dialog).to_contain_text("Official server in São Paulo, Brazil (South America).")
        expect(dialog).to_contain_text("Server in Falkenstein, Germany (Europe).")
        expect(dialog).to_contain_text("One vote per Discord account, and it can't be changed.")
        # Nothing is sent from the launcher: no form, no fields.
        self.assertEqual(dialog.locator("input, select, textarea").count(), 0)
        page.locator("#vote-invite").click()
        page.wait_for_function("() => window.opened.length === 1")
        page.locator("#vote-poll").click()
        expect(dialog).to_be_hidden()
        self.assertEqual(page.evaluate("window.opened"), [
            "https://discord.gg/Ge6uuhhd7s",
            "https://discord.com/channels/1572323494446891122/1572325631100981459",
        ])
        expect(page.locator("#vote-banner-state")).to_have_text("You already opened the poll in Discord.")
        saved = json.loads((self.folder / "data/community-vote.json").read_text())
        self.assertEqual(saved["opened"], True)
        self.assertEqual(saved["played"], {"infinity": 0, "rustendo": 2})

    def test_not_now_keeps_the_vote_in_the_online_tab(self):
        page = self.launcher(played={"infinity": 1})
        page.locator("#vote-open").click()
        page.locator("#vote-later").click()
        expect(page.locator("#vote-dialog")).to_be_hidden()
        page.wait_for_function("api('vote').then(v => !v.prompt && !v.opened)")
        page.locator("#vote-open").click()
        expect(page.locator("#vote-dialog")).to_be_visible()

if __name__ == "__main__":
    unittest.main()
