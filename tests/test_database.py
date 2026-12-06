"""Week 10 integration tests against disposable SQLite databases."""

import secrets
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

import pandas as pd

from app_model.db import connect_database
from app_model.records import (
    COLUMNS, add_record, count_records, delete_record, get_all_records,
    get_columns, load_csv, search_records, update_record,
)
from app_model.schema import create_user_table
from app_model.users import (
    add_user, delete_user, generate_hash, get_all_users, get_user,
    login_user, register_user, update_role,
)
from tests.helpers import record, write_csv


class DatabaseChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.password = secrets.token_urlsafe(18)
        cls.hashed = generate_hash(cls.password)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.folder = Path(self.temp.name)
        self.path = self.folder / "app.db"
        self.conn = connect_database(self.path)
        create_user_table(self.conn)

    def tearDown(self):
        self.conn.close()
        self.temp.cleanup()

    def test_lecturer_schema_and_case_insensitive_registration(self):
        columns = [row[1] for row in self.conn.execute("PRAGMA table_info(users)")]
        self.assertEqual(columns, ["id", "username", "password_hash", "role"])
        self.assertTrue(register_user(self.conn, "Student", self.password)[0])
        self.assertFalse(register_user(self.conn, "sTuDeNt", self.password)[0])
        self.assertTrue(login_user(self.conn, "STUDENT", self.password)[0])
        self.assertEqual(get_user(self.conn, "student")[3], "user")
        self.assertTrue(get_user(self.conn, "student")[2] != self.password)

    def test_wrong_and_unknown_login_have_identical_failure(self):
        add_user(self.conn, "Student", self.hashed)
        wrong = secrets.token_urlsafe(18)
        self.assertEqual(login_user(self.conn, "Student", wrong),
                         login_user(self.conn, "Unknown", wrong))
        self.assertFalse(login_user(self.conn, "Student", "\u00e9" * 37)[0])

    def test_validation_refuses_bad_registration_without_creating_accounts(self):
        for name, value in [("", self.password), ("Bad,Name", self.password),
                            ("Bad\nName", self.password), ("Student", "x"),
                            ("Student", "\u00e9" * 37)]:
            self.assertFalse(register_user(self.conn, name, value)[0])
        self.assertEqual(len(get_all_users(self.conn)), 0)

    def test_corrupt_database_credential_fails_closed(self):
        self.conn.execute("INSERT INTO users(username,password_hash) VALUES (?,?)",
                          ("Broken", "invalid"))
        self.conn.commit()
        self.assertFalse(login_user(self.conn, "Broken", self.password)[0])

    def test_user_values_are_bound_and_user_crud_is_targeted(self):
        name = "' OR '1'='1"
        add_user(self.conn, name, self.hashed)
        add_user(self.conn, "Second", self.hashed)
        self.assertTrue(login_user(self.conn, name, self.password)[0])
        update_role(self.conn, name, "admin")
        self.assertEqual(get_user(self.conn, name)[3], "admin")
        self.assertEqual(get_user(self.conn, "Second")[3], "user")
        delete_user(self.conn, name)
        self.assertEqual(len(get_all_users(self.conn)), 1)

    def test_csv_and_record_crud_persist(self):
        csv = self.folder / "raw.csv"
        write_csv(csv)
        self.assertEqual(load_csv(self.conn, csv), 3)
        self.assertEqual(get_columns(self.conn), COLUMNS)
        added = add_record(self.conn, record(place="Added"))
        self.assertEqual(update_record(self.conn, added, "mag", 7), 1)
        self.assertEqual(delete_record(self.conn, 1), 1)
        with closing(connect_database(self.path)) as other:
            rows = get_all_records(other)
            self.assertEqual(len(rows), 3)
            self.assertEqual(rows.loc[rows.row_id == added, "mag"].iloc[0], 7)

    def test_record_search_and_identifiers_do_not_allow_sql_injection(self):
        add_record(self.conn, record(place="100% Bay"))
        add_record(self.conn, record(place="Other"))
        self.assertEqual(len(search_records(self.conn, "place", "%")), 1)
        self.assertEqual(len(search_records(self.conn, "place", "' OR 1=1 --")), 0)
        with self.assertRaises(ValueError):
            search_records(self.conn, 'place"; DROP TABLE users; --', "")
        with self.assertRaises(ValueError):
            update_record(self.conn, 1, "row_id", 8)
        self.assertEqual(count_records(self.conn), 2)

    def test_bad_values_leave_saved_record_unchanged(self):
        row_id = add_record(self.conn, record())
        for column, value in [("mag", float("inf")), ("depth_km", "bad"),
                              ("time", "not-a-date"), ("place", ""),
                              ("significance", 1.5), ("tsunami", 2)]:
            with self.assertRaises(ValueError):
                update_record(self.conn, row_id, column, value)
        self.assertEqual(get_all_records(self.conn).iloc[0]["mag"], 2)

    def test_invalid_csv_preserves_existing_edits(self):
        add_record(self.conn, record(place="Keep this"))
        path = self.folder / "raw.csv"
        pd.DataFrame([record(mag="invalid")], columns=COLUMNS).to_csv(path, index=False)
        with self.assertRaises(ValueError):
            load_csv(self.conn, path)
        self.assertEqual(get_all_records(self.conn).iloc[0]["place"], "Keep this")

    def test_replacement_rolls_back_if_sql_insert_fails(self):
        add_record(self.conn, record(place="Keep this"))
        path = self.folder / "raw.csv"
        write_csv(path)
        self.conn.execute("""CREATE TRIGGER reject_beta BEFORE INSERT ON records
                             WHEN NEW.place = 'Beta Ridge'
                             BEGIN SELECT RAISE(ABORT, 'test constraint'); END""")
        self.conn.commit()
        with self.assertRaises(sqlite3.IntegrityError):
            load_csv(self.conn, path)
        self.assertEqual(count_records(self.conn), 1)
        self.assertEqual(get_all_records(self.conn).iloc[0]["place"], "Keep this")

    def test_empty_and_missing_rows_are_safe(self):
        self.assertTrue(get_all_records(self.conn).empty)
        self.assertEqual(get_columns(self.conn), COLUMNS)
        self.assertEqual(delete_record(self.conn, 999), 0)
        add_record(self.conn, record())
        self.assertEqual(update_record(self.conn, 999, "mag", 3), 0)
