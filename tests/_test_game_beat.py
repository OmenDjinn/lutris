"""Tests for Game.beat, the heartbeat that watches a running game."""

from unittest import TestCase
from unittest.mock import MagicMock, patch

from lutris.database.games import add_game, delete_game
from lutris.game import Game
from lutris.util.test_config import setup_test_environment

setup_test_environment()


class TestBeat(TestCase):
    def setUp(self):
        game_id = add_game(name="Beat Game", slug="beat-game", runner="linux", installed=1, configpath="beat-game")
        self.addCleanup(delete_game, game_id)
        self.game = Game(game_id)
        self.game.game_thread = MagicMock(error=None, is_running=True)
        self.game.prelaunch_executor = None
        self.game.killswitch = None
        self.runner = MagicMock()
        self.runner.name = "linux"
        self.runner.keep_game_alive.return_value = False
        self.game.runner = self.runner
        for mock_patch in (
            patch.object(Game, "on_game_quit"),
            patch.object(Game, "get_game_pids", return_value=set()),
        ):
            mock_patch.start()
            self.addCleanup(mock_patch.stop)

    def test_running_game_thread_needs_no_scan_of_processes(self):
        self.assertTrue(self.game.beat())
        self.game.get_game_pids.assert_not_called()
        self.game.on_game_quit.assert_not_called()
        self.runner.keep_game_alive.assert_called_once_with(set(), True)

    def test_stopped_game_thread_without_processes_ends_the_game(self):
        self.game.game_thread.is_running = False
        self.assertFalse(self.game.beat())
        self.game.get_game_pids.assert_called_once_with()
        self.game.on_game_quit.assert_called_once_with()

    def test_stopped_game_thread_with_processes_left_is_cleaned_up(self):
        self.game.game_thread.is_running = False
        self.game.get_game_pids.return_value = {1234}
        self.assertFalse(self.game.beat())
        self.runner.force_stop_game.assert_called_once_with({1234})
        self.game.on_game_quit.assert_called_once_with()

    def test_stopped_game_thread_with_processes_is_kept_alive_when_the_runner_says_so(self):
        self.game.game_thread.is_running = False
        self.game.get_game_pids.return_value = {1234}
        self.runner.keep_game_alive.return_value = True
        self.assertTrue(self.game.beat())
        self.runner.keep_game_alive.assert_called_once_with({1234}, False)
        self.game.on_game_quit.assert_not_called()

    def test_running_prelaunch_script_is_still_watched_while_the_game_thread_runs(self):
        self.game.prelaunch_executor = MagicMock(is_running=True)
        self.game.prelaunch_executor.game_process.pid = 77
        self.game.get_game_pids.return_value = {77}
        self.assertFalse(self.game.beat())
        self.game.get_game_pids.assert_called_once_with()
        self.game.on_game_quit.assert_called_once_with()
