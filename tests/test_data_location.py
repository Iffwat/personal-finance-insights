"""Where the database lives, and moving data out of the old app folder."""
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from storage import database


class LegacyMigrationTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        root = Path(self.temp_dir.name)
        self.saved = (database.DATA_DIR, database.DB_PATH, database.HOME_DATA_DIR, database.LEGACY_DATA_DIR)
        database.LEGACY_DATA_DIR = root / "app" / "data"
        database.HOME_DATA_DIR = root / "home"
        self.use(database.HOME_DATA_DIR)

    def tearDown(self):
        database.DATA_DIR, database.DB_PATH, database.HOME_DATA_DIR, database.LEGACY_DATA_DIR = self.saved
        self.temp_dir.cleanup()

    def use(self, folder):
        database.DATA_DIR = folder
        database.DB_PATH = folder / "finance.sqlite3"

    def make_legacy(self, value):
        chosen = (database.DATA_DIR, database.DB_PATH)
        self.use(database.LEGACY_DATA_DIR)
        database.set_setting("marker", value)
        (database.LEGACY_DATA_DIR / "backups").mkdir()
        (database.LEGACY_DATA_DIR / "backups" / "old.sqlite3").write_bytes(b"backup")
        database.DATA_DIR, database.DB_PATH = chosen

    def test_copies_database_and_backups_and_keeps_the_original(self):
        self.make_legacy("from the app folder")
        self.assertEqual(database.get_setting("marker"), "from the app folder")
        self.assertTrue((database.HOME_DATA_DIR / "backups" / "old.sqlite3").exists())
        with closing(sqlite3.connect(str(database.LEGACY_DATA_DIR / "finance.sqlite3"))) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM settings").fetchone()[0], 1)

    def test_never_overwrites_existing_data(self):
        database.set_setting("marker", "current")
        self.make_legacy("stale")
        database._initialized_paths.discard(str(database.DB_PATH))
        self.assertEqual(database.get_setting("marker"), "current")

    def test_custom_folder_is_left_empty(self):
        self.make_legacy("from the app folder")
        self.use(Path(self.temp_dir.name) / "custom")
        self.assertIsNone(database.get_setting("marker"))


if __name__ == "__main__":
    unittest.main()
