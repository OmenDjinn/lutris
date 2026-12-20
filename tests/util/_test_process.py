import os
import subprocess
import sys
import time
from unittest import TestCase
from unittest.mock import patch

from lutris.runners.runner import Runner
from lutris.util.process import Process


class TestGamePidFilter(TestCase):
    """The game's processes are found by game folder in the command line and by LUTRIS_GAME_UUID in the environment."""

    def setUp(self):
        self.children = []
        self.addCleanup(self._reap)

    def _reap(self):
        for child in self.children:
            child.kill()
            child.wait()

    def _spawn(self, uuid, folder):
        env = dict(os.environ, LUTRIS_GAME_UUID=uuid)
        code = "import time; time.sleep(30)  # %s" % folder
        child = subprocess.Popen([sys.executable, "-c", code, folder], env=env)
        self.children.append(child)
        for _ in range(500):  # until the new process has replaced the command line and environment of its parent
            if folder in (Process(child.pid).cmdline or ""):
                break
            time.sleep(0.01)
        return child.pid

    def test_has_environ_value(self):
        pid = self._spawn("abc", "/games/one")
        self.assertTrue(Process(pid).has_environ_value("LUTRIS_GAME_UUID", "abc"))
        self.assertFalse(Process(pid).has_environ_value("LUTRIS_GAME_UUID", "ab"))
        self.assertFalse(Process(pid).has_environ_value("LUTRIS_GAME_UUID", "abcd"))
        self.assertFalse(Process(pid).has_environ_value("UTRIS_GAME_UUID", "abc"))
        self.assertFalse(Process(pid).has_environ_value("NO_SUCH_VARIABLE", "abc"))

    def test_has_environ_value_matches_environ(self):
        """has_environ_value answers exactly like `environ.get(name) == value`, whatever the environment looks like."""
        environments = [
            "",
            "\x00",
            "LUTRIS_GAME_UUID=abc",
            "LUTRIS_GAME_UUID=abc\x00",
            "PATH=/bin\x00LUTRIS_GAME_UUID=abc\x00",
            "LUTRIS_GAME_UUID=abc\x00PATH=/bin\x00",
            "PATH=/bin\x00LUTRIS_GAME_UUID=abcd\x00",
            "PATH=/bin\x00LUTRIS_GAME_UUID=xabc\x00",
            "PATH=/bin\x00LUTRIS_GAME_UUID=abc=def\x00",
            "PATH=/bin\x00LUTRIS_GAME_UUID=\x00",
            "PATH=/bin\x00XLUTRIS_GAME_UUID=abc\x00",
            "PATH=/bin\x00FOO=LUTRIS_GAME_UUID=abc\x00",
            "PATH=/bin\x00FOO=x LUTRIS_GAME_UUID=abc\x00",
            "PATH=/bin\x00LUTRIS_GAME_UUID\x00abc\x00",
            "LUTRIS_GAME_UUID=xyz\x00LUTRIS_GAME_UUID=abc\x00",  # a variable set twice: the last entry wins
            "LUTRIS_GAME_UUID=abc\x00LUTRIS_GAME_UUID=xyz\x00",
            "LUTRIS_GAME_UUID=abc\x00LUTRIS_GAME_UUID=abc\x00",
            "FOO=\ufffd\ufffd\x00LUTRIS_GAME_UUID=abc\x00",
            "lutris_game_uuid=abc\x00",
        ]
        for environment in environments:
            for value in ("abc", "ab", "abcd", "xyz", "abc=def", ""):
                with patch.object(Process, "_read_content", return_value=environment.strip("\x00")):
                    process = Process(1)
                    expected = process.environ.get("LUTRIS_GAME_UUID") == value
                    self.assertEqual(
                        process.has_environ_value("LUTRIS_GAME_UUID", value), expected, (environment, value)
                    )

    def test_has_environ_value_of_missing_process(self):
        child = subprocess.Popen([sys.executable, "-c", "pass"])
        child.wait()
        self.assertFalse(Process(child.pid).has_environ_value("LUTRIS_GAME_UUID", "abc"))

    def test_filter_game_pids(self):
        mine = self._spawn("abc", "/games/one")
        other_uuid = self._spawn("xyz", "/games/one")
        other_folder = self._spawn("abc", "/games/two")
        runner = Runner.__new__(Runner)
        with patch.object(Runner, "system_config", {}):
            found = runner.filter_game_pids([mine, other_uuid, other_folder], "abc", "/games/one")
        self.assertEqual(found, {mine})
