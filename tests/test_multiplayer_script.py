"""Isolated multiplayer harness checks without a game or network."""
import json
import os
from pathlib import Path
import runpy
import signal
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
with patch.object(sys, "path", [str(SCRIPTS), *sys.path]):
    harness = runpy.run_path(str(SCRIPTS / "test-multiplayer.py"))


class MultiplayerScriptTests(unittest.TestCase):
    def test_binary_overrides_without_cargo(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {"MK8_TEST_BINARIES": tmp}, clear=True):
            for stem in ("Launcher", "mk8-relay"):
                binary = Path(tmp) / (stem + ".exe" if os.name == "nt" else stem)
                binary.touch()
                self.assertEqual(harness["tool_path"](stem), binary.resolve())
            os.environ["MK8_TEST_LAUNCHER"] = str(binary)
            self.assertEqual(harness["tool_path"]("Launcher"), binary.resolve())

    def test_only_session_copy_loses_dlc(self):
        with tempfile.TemporaryDirectory() as tmp:
            local = Path(tmp)
            folder = local / "session"
            folder.mkdir()
            original = {"files": {"game": {}, "dlc-contents": {}, "dlc-manifest": {}}, "dlc_supported": True}
            source = local / "candidate.json"
            source.write_text(json.dumps(original))
            harness["copy_candidate"](local, folder)
            self.assertEqual(json.loads(source.read_text()), original)
            self.assertEqual(json.loads((folder / source.name).read_text()),
                             {"files": {"game": {}}, "dlc_supported": False})

    @unittest.skipUnless(os.name == "posix", "POSIX process groups")
    def test_cleanup_after_launcher_exits(self):
        child = Mock(pid=71, stdout=None)
        child.poll.return_value = 0
        with patch.object(os, "killpg", side_effect=ProcessLookupError) as kill:
            harness["kill_child"](child)
            kill.assert_called_once_with(child.pid, signal.SIGKILL)
        child.wait.assert_called_once_with(timeout=15)
