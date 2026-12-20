import os
import subprocess
import sys
import unittest
from unittest.mock import patch

from lutris.util import moddb

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class ModDBLazyImportTests(unittest.TestCase):
    def test_importing_helper_module_does_not_import_moddb_library(self):
        # Run in a fresh interpreter: this process may already have imported the library.
        code = "import sys; import lutris.util.moddb; sys.exit(1 if 'moddb' in sys.modules else 0)"
        env = {**os.environ, "PYTHONPATH": REPO_ROOT + os.pathsep + os.environ.get("PYTHONPATH", "")}
        result = subprocess.run([sys.executable, "-c", code], cwd=REPO_ROOT, env=env, check=False)
        self.assertEqual(result.returncode, 0, "importing lutris.util.moddb must not import the moddb library")

    def test_default_loads_library_when_object_is_made(self):
        fake_lib = type("FakeLib", (), {"parse_page": staticmethod(lambda url: None)})
        with patch.object(moddb, "_try_import_moddb_library", return_value=fake_lib) as loader:
            helper = moddb.ModDB()
        loader.assert_called_once_with()
        self.assertIs(helper.moddb_lib, fake_lib)
        self.assertIs(helper.parse, fake_lib.parse_page)

    def test_explicit_none_means_no_library(self):
        with patch.object(moddb, "_try_import_moddb_library") as loader:
            helper = moddb.ModDB(moddb_lib=None)
        loader.assert_not_called()
        self.assertIsNone(helper.moddb_lib)
        self.assertEqual(helper.transform_url("https://www.moddb.com/downloads/x"), "https://www.moddb.com/downloads/x")

    def test_injected_library_is_used_as_is(self):
        fake_lib = type("FakeLib", (), {"parse_page": staticmethod(lambda url: None)})
        with patch.object(moddb, "_try_import_moddb_library") as loader:
            helper = moddb.ModDB(moddb_lib=fake_lib)
        loader.assert_not_called()
        self.assertIs(helper.moddb_lib, fake_lib)

    def test_missing_library_gives_a_plain_helper(self):
        with patch.object(moddb.importlib, "import_module", side_effect=ImportError("no moddb")):
            with patch.object(moddb, "logger") as log:
                helper = moddb.ModDB()
        log.warning.assert_called_once()
        self.assertIsNone(helper.moddb_lib)
        self.assertIsNone(helper.parse)
