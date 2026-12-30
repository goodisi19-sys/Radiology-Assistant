"""Upgrade / reinstall regressions: versioned SQLite snapshots and glossary."""
import json
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest

from upgrade_safety import finish_upgrade, migrate_glossary, prepare_upgrade


class UpgradeSafetyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.data = Path(self.temp.name) / "user-data"
        self.data.mkdir()
        self.version = Path(self.temp.name) / "build_version.json"
        with closing(sqlite3.connect(self.data / "radiology_library.sqlite3")) as db:
            db.execute("CREATE TABLE ai_chat_sessions(id INTEGER PRIMARY KEY, title TEXT)")
            db.execute("INSERT INTO ai_chat_sessions VALUES(1, 'Сохранённая история')")
            db.execute("CREATE TABLE verified_standards(id INTEGER PRIMARY KEY, content TEXT)")
            db.execute("INSERT INTO verified_standards VALUES(1, 'Мой шаблон')")
            db.execute("CREATE TABLE app_settings(key TEXT PRIMARY KEY, value TEXT)")
            db.execute("INSERT INTO app_settings VALUES('ai_mode', 'Расширенный')")
            db.commit()

    def versioned(self, value):
        self.version.write_text(json.dumps({"version": value}), encoding="utf-8")
        return prepare_upgrade(self.data, self.version)

    def test_backup_before_upgrade_preserves_history_and_settings(self):
        current = self.versioned("1.0.10")
        self.assertEqual(current, "1.0.10")
        backups = list((self.data / "backups").glob("before-upgrade-*.sqlite3"))
        self.assertEqual(len(backups), 1)
        with closing(sqlite3.connect(backups[0])) as db:
            self.assertEqual(db.execute("SELECT title FROM ai_chat_sessions").fetchone()[0], "Сохранённая история")
            self.assertEqual(db.execute("SELECT content FROM verified_standards").fetchone()[0], "Мой шаблон")
        finish_upgrade(self.data, current)
        self.versioned("1.0.10")
        self.assertEqual(len(list((self.data / "backups").glob("*.sqlite3"))), 1)
        self.versioned("1.0.11")
        self.assertEqual(len(list((self.data / "backups").glob("*.sqlite3"))), 2)
        with closing(sqlite3.connect(self.data / "radiology_library.sqlite3")) as db:
            self.assertEqual(db.execute("SELECT value FROM app_settings WHERE key='ai_mode'").fetchone()[0], "Расширенный")

    def test_unpackaged_dev_mode_does_not_create_backup(self):
        self.assertIsNone(prepare_upgrade(self.data, self.data / "missing.json"))
        self.assertFalse((self.data / "backups").exists())

    def test_glossary_migrates_once_without_overwrite(self):
        old = Path(self.temp.name) / "old-program"
        old.mkdir()
        (old / "med_glossary.json").write_text('{"term": "old"}', encoding="utf-8")
        path = migrate_glossary(self.data, old)
        self.assertEqual(path.read_text(encoding="utf-8"), '{"term": "old"}')
        path.write_text('{"term": "my newer preference"}', encoding="utf-8")
        (old / "med_glossary.json").write_text('{"term": "older"}', encoding="utf-8")
        self.assertEqual(migrate_glossary(self.data, old).read_text(encoding="utf-8"), '{"term": "my newer preference"}')


if __name__ == "__main__":
    unittest.main()
