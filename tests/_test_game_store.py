from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import MagicMock

from gi.repository import Gtk

from lutris.gui.views import (
    COL_ID,
    COL_INSTALLED,
    COL_LASTPLAYED,
    COL_MEDIA_PATHS,
    COL_NAME,
    COL_PLATFORM,
    COL_PLAYTIME,
    COL_SORTNAME,
    COL_YEAR,
)
from lutris.gui.views.store import GameStore
from lutris.util.test_config import setup_test_environment

setup_test_environment()


def fake_item(game_id="7", name="A game", sortname="", year=None, media=None):
    return SimpleNamespace(
        id=game_id,
        slug="a-game",
        name=name,
        sortname=sortname,
        year=year,
        runner="linux",
        runner_text="Linux",
        platform="Linux & <more>",
        lastplayed=1700000000,
        lastplayed_text="Nov 2023",
        installed=True,
        installed_at=1690000000,
        installed_at_text="Jul 2023",
        playtime=2.5,
        playtime_text="2.5 hours",
        get_media_paths=lambda: media if media is not None else [],
    )


class TestGameStoreAddItem(TestCase):
    def setUp(self):
        self.game_store = GameStore(None, MagicMock())

    def row(self, game_id):
        path = self.game_store.get_path_by_id(game_id)
        self.assertIsNotNone(path)
        return self.game_store.store[path]

    def test_all_columns_are_filled(self):
        media = ["a", "b"]
        self.game_store.add_item(fake_item(year="2001", media=media))
        row = self.row("7")
        self.assertEqual(row[COL_ID], "7")
        self.assertEqual(row[COL_NAME], "A game")
        self.assertEqual(row[COL_SORTNAME], "A game")  # falls back to the name
        self.assertEqual(row[COL_YEAR], "2001")
        self.assertEqual(row[COL_PLATFORM], "Linux &amp; &lt;more&gt;")
        self.assertEqual(row[COL_LASTPLAYED], 1700000000)
        self.assertTrue(row[COL_INSTALLED])
        self.assertEqual(row[COL_PLAYTIME], 2.5)
        self.assertEqual(row[COL_MEDIA_PATHS], media)

    def test_missing_values_stay_empty(self):
        self.game_store.add_item(fake_item(sortname="Zed", year=None))
        row = self.row("7")
        self.assertEqual(row[COL_SORTNAME], "Zed")
        self.assertIsNone(row[COL_YEAR])

    def test_rows_are_found_by_id_and_kept_in_order(self):
        for number in range(5):
            self.game_store.add_item(fake_item(game_id=str(number), name="game %d" % number))
        self.assertEqual(len(self.game_store.store), 5)
        self.assertEqual(self.row("3")[COL_NAME], "game 3")
        self.assertIsInstance(self.game_store.store, Gtk.ListStore)
