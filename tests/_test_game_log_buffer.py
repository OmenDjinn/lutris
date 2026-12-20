"""Tests for when a game's output is copied into a Gtk.TextBuffer."""

import os
import tempfile
from unittest import TestCase
from unittest.mock import MagicMock, patch

from lutris.database.games import add_game, delete_game
from lutris.game import Game
from lutris.monitored_command import MonitoredCommand
from lutris.util.log import LOG_BUFFERS
from lutris.util.test_config import setup_test_environment

setup_test_environment()


class TestLogBuffer(TestCase):
    def setUp(self):
        game_id = add_game(name="Some Game", slug="some-game", runner="linux", installed=1, configpath="some-game")
        self.addCleanup(delete_game, game_id)
        self.game = Game(game_id)
        self.addCleanup(LOG_BUFFERS.pop, self.game.id, None)
        self.game.game_runtime_config = {
            "args": ["true"],
            "env": {},
            "terminal": None,
            "include_processes": [],
            "exclude_processes": [],
        }
        self.game.timer = MagicMock()
        handle, now_playing = tempfile.mkstemp(prefix="now-playing-")
        os.close(handle)
        self.addCleanup(os.unlink, now_playing)
        runner_class = type(self.game.runner)
        for mock_patch in (
            patch.object(Game, "now_playing_path", now_playing),
            patch.object(runner_class, "attach_log_handlers"),
            patch.object(MonitoredCommand, "start"),
            patch.object(MonitoredCommand, "log_handler_console_output"),
            patch("lutris.game.GAME_STARTED"),
            patch("lutris.game.GLib.timeout_add"),
        ):
            mock_patch.start()
            self.addCleanup(mock_patch.stop)

    def start_game(self, launch_only):
        application = MagicMock(quit_on_game_exit=launch_only, window=None)
        with patch("lutris.game.Gio.Application.get_default", return_value=application):
            self.game.start_game()
        return self.game.game_thread

    def feed(self, text):
        for handler in self.game.game_thread.log_handlers:
            handler(text)

    def test_a_launch_only_client_does_not_copy_the_output(self):
        command = self.start_game(launch_only=True)
        self.assertNotIn(command.log_handler_buffer, command.log_handlers)
        self.assertNotIn(self.game.id, LOG_BUFFERS)

    def test_the_output_is_still_kept_for_the_error_scan(self):
        command = self.start_game(launch_only=True)
        self.feed("error while loading shared libraries: libx.so\n")
        self.assertIn("error while loading", command.stdout)

    def test_a_client_with_a_window_copies_the_output(self):
        command = self.start_game(launch_only=False)
        self.assertIn(command.log_handler_buffer, command.log_handlers)
        self.assertIs(LOG_BUFFERS[self.game.id], command.log_buffer)

    def test_a_log_window_opened_later_gets_the_earlier_and_the_later_output(self):
        self.start_game(launch_only=True)
        self.feed("early\n")
        buffer = self.game.log_buffer
        self.feed("late\n")
        text = buffer.get_text(buffer.get_start_iter(), buffer.get_end_iter(), True)
        self.assertEqual(text, "early\nlate\n")

    def test_an_existing_buffer_is_kept_in_a_launch_only_client(self):
        buffer = self.game.log_buffer
        command = self.start_game(launch_only=True)
        self.assertIs(command.log_buffer, buffer)
        self.feed("hello\n")
        self.assertEqual(buffer.get_text(buffer.get_start_iter(), buffer.get_end_iter(), True), "hello\n")


class TestIsLaunchOnlyClient(TestCase):
    def setUp(self):
        self.game = Game(None)

    def check(self, application):
        with patch("lutris.game.Gio.Application.get_default", return_value=application):
            return self.game.is_launch_only_client

    def test_true_when_the_application_quits_with_the_game(self):
        self.assertTrue(self.check(MagicMock(quit_on_game_exit=True, window=None)))

    def test_true_when_the_window_is_hidden(self):
        window = MagicMock()
        window.get_visible.return_value = False
        self.assertTrue(self.check(MagicMock(quit_on_game_exit=True, window=window)))

    def test_false_when_the_window_is_shown(self):
        window = MagicMock()
        window.get_visible.return_value = True
        self.assertFalse(self.check(MagicMock(quit_on_game_exit=True, window=window)))

    def test_false_when_the_application_stays_open(self):
        self.assertFalse(self.check(MagicMock(quit_on_game_exit=False, window=None)))

    def test_false_without_an_application(self):
        self.assertFalse(self.check(None))


class TestWindowShown(TestCase):
    """When the window of a launch-only client is shown, the running games get a log buffer."""

    def test_running_games_get_a_buffer_when_the_window_is_shown(self):
        from lutris.gui.application import LutrisApplication

        reads = []

        class FakeGame:
            @property
            def log_buffer(self):
                reads.append(self)

        game = FakeGame()
        application = MagicMock()
        application.get_running_games.return_value = [game]
        window = MagicMock()
        window.get_visible.return_value = True
        LutrisApplication.on_window_visibility_changed(application, window, None)
        self.assertEqual(reads, [game])

    def test_nothing_is_done_when_the_window_is_hidden(self):
        from lutris.gui.application import LutrisApplication

        application = MagicMock()
        window = MagicMock()
        window.get_visible.return_value = False
        LutrisApplication.on_window_visibility_changed(application, window, None)
        self.assertFalse(application.get_running_games.called)
