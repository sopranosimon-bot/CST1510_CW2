"""Backups, exact credential preservation and repeatable migration."""

import secrets
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from app_model.db import connect_database
from app_model.records import count_records, delete_record, get_all_records, update_record
from app_model.schema import create_user_table
from app_model.users import generate_hash, get_all_users, get_user, login_user, migrate_users_file
from load_data import run_migration
from tests.helpers import write_csv


class MigrationChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.password = secrets.token_urlsafe(18)
        cls.hashed = generate_hash(cls.password)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.folder = Path(self.temp.name)
        self.db = self.folder / "app.db"
        write_csv(self.folder / "raw.csv")
        self.users = self.folder / "users.txt"
        self.users.write_text("\nmalformed\nbroken,invalid\nStudent," + self.hashed
                              + "\nSTUDENT," + self.hashed + "\n", encoding="utf-8")

    def tearDown(self):
        self.temp.cleanup()

    def test_migration_preserves_hash_and_source_without_rehashing(self):
        original = self.users.read_bytes()
        with closing(connect_database(self.db)) as conn:
            create_user_table(conn)
            with patch("app_model.users.generate_hash", side_effect=AssertionError("Must not rehash")):
                self.assertEqual(migrate_users_file(conn, self.users), 1)
                self.assertEqual(migrate_users_file(conn, self.users), 0)
            self.assertTrue(get_user(conn, "student")[2] == self.hashed)
            self.assertTrue(login_user(conn, "student", self.password)[0])
            self.assertEqual(len(get_all_users(conn)), 1)
        self.assertTrue(self.users.read_bytes() == original)

    def test_backup_happens_before_changes_and_repeat_run_keeps_edits(self):
        original_users = self.users.read_bytes()
        original_csv = (self.folder / "raw.csv").read_bytes()
        first = run_migration(self.folder, self.db)
        self.assertEqual(first["users_added"], 1)
        self.assertTrue((first["backup"] / "users.txt").read_bytes() == original_users)
        self.assertTrue((first["backup"] / "raw.csv").read_bytes() == original_csv)
        with closing(connect_database(self.db)) as conn:
            update_record(conn, 1, "mag", 9)
            delete_record(conn, 2)
        second = run_migration(self.folder, self.db)
        self.assertIsNone(second["records_loaded"])
        self.assertEqual(second["users_added"], 0)
        self.assertEqual(second["records"], 2)
        with closing(connect_database(self.db)) as conn:
            self.assertEqual(get_all_records(conn).iloc[0]["mag"], 9)
        with closing(connect_database(second["backup"] / "app.db")) as conn:
            self.assertEqual(count_records(conn), 2)
            self.assertEqual(get_all_records(conn).iloc[0]["mag"], 9)
        self.assertTrue(self.users.read_bytes() == original_users)
        self.assertTrue((self.folder / "raw.csv").read_bytes() == original_csv)

    def test_explicit_replacement_restores_csv_but_preserves_accounts(self):
        run_migration(self.folder, self.db)
        with closing(connect_database(self.db)) as conn:
            update_record(conn, 1, "mag", 9)
        result = run_migration(self.folder, self.db, replace_records=True)
        self.assertEqual(result["records_loaded"], 3)
        with closing(connect_database(self.db)) as conn:
            self.assertEqual(get_all_records(conn).iloc[0]["mag"], 2)
            self.assertTrue(get_user(conn, "student")[2] == self.hashed)

    def test_deleted_all_records_stay_empty_on_repeat_import(self):
        run_migration(self.folder, self.db)
        with closing(connect_database(self.db)) as conn:
            for row_id in get_all_records(conn).row_id:
                delete_record(conn, int(row_id))
        result = run_migration(self.folder, self.db)
        self.assertIsNone(result["records_loaded"])
        self.assertEqual(result["records"], 0)

    def test_failed_backup_prevents_database_creation(self):
        with patch("load_data.backup_local_data", side_effect=OSError()):
            with self.assertRaises(OSError):
                run_migration(self.folder, self.db)
        self.assertFalse(self.db.exists())
