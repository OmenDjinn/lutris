"""Tests for when a game output is copied into a Gtk.TextBuffer."""

from unittest import TestCase
from unittest.mock import MagicMock, patch

from lutris.database.games import add_game, delete_game
from lutris.game import LOG_BUFFERS, Game
from lutris.util.test_config import setup_test_environment

setup_test_environment()


class TestLogBufferForLaunch(TestCase):
    def setUp(self):
        game_id = add_game(name="Log Game", slug="log-game", runner="linux", installed=1, configpath="log-game")
        self.addCleanup(delete_game, game_id)
        self.game = Game(game_id)
        self.addCleanup(LOG_BUFFERS.pop, game_id, None)
        self.runtime_config = {
            "args": ["true"],
            "working_dir": None,
            "env": {"LUTRIS_GAME_UUID": "uuid"},
            "terminal": None,
            "include_processes": [],
            "exclude_processes": [],
        }
        for mock_patch in (
            patch("lutris.game.GAME_STARTED"),
            patch("lutris.game.settings.read_setting", return_value=""),
            patch("lutris.game.GLib.timeout_add", return_value=1),
        ):
            mock_patch.start()
            self.addCleanup(mock_patch.stop)
        self.game.game_runtime_config = self.runtime_config
        runner = MagicMock()
        runner.name = "linux"
        self.game.runner = runner
        self.game.timer = MagicMock()

    def start_game(self, quit_on_game_exit, window=None):
        application = MagicMock(quit_on_game_exit=quit_on_game_exit, window=window)
        with patch("lutris.game.Gio.Application.get_default", return_value=application):
            with patch("lutris.game.MonitoredCommand") as command_class:
                self.game.start_game()
        return command_class.call_args.kwargs["log_buffer"]

    def test_client_with_a_window_makes_a_log_buffer(self):
        log_buffer = self.start_game(quit_on_game_exit=False)
        self.assertIsNotNone(log_buffer)
        self.assertIs(LOG_BUFFERS[self.game.id], log_buffer)

    def test_client_started_only_for_the_game_makes_no_log_buffer(self):
        self.assertIsNone(self.start_game(quit_on_game_exit=True))
        self.assertNotIn(self.game.id, LOG_BUFFERS)

    def test_existing_log_buffer_is_still_used_without_a_window(self):
        self.game.log_buffer  # noqa: B018 - creating it is the point
        self.assertIs(self.start_game(quit_on_game_exit=True), LOG_BUFFERS[self.game.id])

    def test_launch_only_client_with_a_hidden_window_makes_no_log_buffer(self):
        window = MagicMock()
        window.get_visible.return_value = False
        self.assertIsNone(self.start_game(quit_on_game_exit=True, window=window))
        self.assertNotIn(self.game.id, LOG_BUFFERS)

    def test_launch_only_client_with_a_shown_window_makes_a_log_buffer(self):
        window = MagicMock()
        window.get_visible.return_value = True
        log_buffer = self.start_game(quit_on_game_exit=True, window=window)
        self.assertIsNotNone(log_buffer)
        self.assertIs(LOG_BUFFERS[self.game.id], log_buffer)


class TestWindowShown(TestCase):
    """When the window of a launch-only client is shown, the running games get a log buffer."""

    @staticmethod
    def show_window(visible):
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
        window.get_visible.return_value = visible
        LutrisApplication.on_window_visibility_changed(application, window, None)
        return reads, game

    def test_running_games_get_a_buffer_when_the_window_is_shown(self):
        reads, game = self.show_window(True)
        self.assertEqual(reads, [game])

    def test_nothing_is_done_when_the_window_is_hidden(self):
        reads, _game = self.show_window(False)
        self.assertEqual(reads, [])

    def test_a_buffer_made_while_the_game_runs_holds_the_earlier_output(self):
        game = Game(None)
        game.game_thread = MagicMock()
        game.game_thread.stdout = "early\nlater\n"
        self.addCleanup(LOG_BUFFERS.pop, game.id, None)
        buffer = game.log_buffer
        self.assertEqual(buffer.get_text(buffer.get_start_iter(), buffer.get_end_iter(), True), "early\nlater\n")
        game.game_thread.set_log_buffer.assert_called_once_with(buffer)
