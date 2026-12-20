import subprocess
import time
from unittest import TestCase
from unittest.mock import patch

from gi.repository import Gtk

from lutris.monitored_command import MonitoredCommand
from lutris.util.test_config import setup_test_environment

setup_test_environment()


class TestGameProcessHasExited(TestCase):
    def start_process(self, *args):
        command = MonitoredCommand(["true"])
        command.game_process = subprocess.Popen(list(args))
        return command

    def test_running_process_has_not_exited(self):
        command = self.start_process("sleep", "30")
        try:
            self.assertFalse(command.game_process_has_exited)
        finally:
            command.game_process.kill()
            command.game_process.wait()

    def test_exited_process_is_left_to_be_reaped(self):
        command = self.start_process("sh", "-c", "exit 3")
        deadline = time.monotonic() + 10
        while not command.game_process_has_exited:
            self.assertLess(time.monotonic(), deadline, "the process was never reported as exited")
            time.sleep(0.01)
        # game_process_has_exited must not reap the process, or on_stop() could no longer collect its exit status
        self.assertEqual(command.game_process.wait(), 3)

    def test_command_that_never_started_has_exited(self):
        self.assertTrue(MonitoredCommand(["true"]).game_process_has_exited)


@patch("lutris.monitored_command.MAX_LOG_CHARS", 1000)
@patch("lutris.monitored_command.HEAD_LOG_CHARS", 200)
class TestLogCap(TestCase):
    """The game output kept in memory is limited, but its first part is kept for the error scan."""

    @staticmethod
    def line(number: int) -> str:
        return "%05d %s\n" % (number, "x" * 40)

    def test_short_output_is_kept_whole(self):
        command = MonitoredCommand(["true"])
        for number in range(10):
            command.log_handler_stdout(self.line(number))
        self.assertEqual(command.stdout, "".join(self.line(number) for number in range(10)))
        self.assertEqual(command.stdout_for_error_scan, command.stdout)

    def test_old_output_is_dropped_and_the_newest_is_kept(self):
        command = MonitoredCommand(["true"])
        for number in range(1000):
            command.log_handler_stdout(self.line(number))
        self.assertLessEqual(len(command.stdout), 1250)
        self.assertTrue(command.stdout.endswith(self.line(999)))
        self.assertRegex(command.stdout, r"\A\d{5} x{40}\n")
        self.assertNotIn(self.line(0), command.stdout)

    def test_error_scan_still_sees_the_start_of_the_output(self):
        command = MonitoredCommand(["true"])
        command.log_handler_stdout("error while loading shared libraries: libfoo.so\n")
        for number in range(1000):
            command.log_handler_stdout(self.line(number))
        self.assertNotIn("error while loading", command.stdout)
        self.assertIn("error while loading", command.stdout_for_error_scan)

    def test_log_buffer_is_cut_at_a_line_start(self):
        command = MonitoredCommand(["true"])
        log_buffer = Gtk.TextBuffer()
        command.set_log_buffer(log_buffer)
        for number in range(1000):
            command.log_handler_buffer(self.line(number))
        text = log_buffer.get_text(log_buffer.get_start_iter(), log_buffer.get_end_iter(), True)
        self.assertLessEqual(len(text), 1250)
        self.assertTrue(text.endswith(self.line(999)))
        self.assertRegex(text, r"\A\d{5} x{40}\n")
