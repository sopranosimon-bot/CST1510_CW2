"""Registration uses real authentication helpers and disposable SQLite fixtures."""

import os
import secrets
import sqlite3
import tempfile
import unittest
from contextlib import closing, contextmanager
from pathlib import Path
from unittest.mock import patch

from streamlit.proto.TextInput_pb2 import TextInput
from streamlit.testing.v1 import AppTest

from app_model.db import connect_database
from app_model.records import add_record
from app_model.schema import create_user_table
from app_model.users import add_user, generate_hash, is_valid_hash, register_user
from tests.helpers import record

APP = Path(__file__).resolve().parents[1] / "main.py"


class StreamlitRegistrationChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.existing_hash = generate_hash(secrets.token_urlsafe(18))

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        self.path = self.folder / "app.db"
        self.password = secrets.token_urlsafe(18)
        with closing(connect_database(self.path)) as conn:
            create_user_table(conn)
            add_user(conn, "Student", self.existing_hash, role="admin")
            add_record(conn, record(mag=4.2))
            add_record(conn, record(place="Other synthetic location", mag=5.0))
        environment = patch.dict(os.environ, {"CST1510_DB_PATH": str(self.path)})
        environment.start()
        self.addCleanup(environment.stop)

    def new_app(self):
        app = AppTest.from_file(APP, default_timeout=10).run()
        self.assertEqual(len(app.exception), 0)
        return app

    def submit(self, app, username, password, confirmation=None):
        if confirmation is None:
            confirmation = password
        app.text_input(key="register_username").input(username)
        app.text_input(key="register_password").input(password)
        app.text_input(key="register_confirm_password").input(confirmation)
        app.button(key="register_submit").click().run()
        self.assertEqual(len(app.exception), 0)
        self.assert_logged_out(app)
        state = app.session_state.to_dict()
        for key in ("register_password", "register_confirm_password"):
            self.assertTrue(app.text_input(key=key).value == "")
            self.assertTrue(state.get(key, "") == "")
        for secret in (password, confirmation):
            if secret:
                self.assertFalse(any(isinstance(value, str) and value == secret
                                     for value in state.values()))
        return app

    def assert_logged_out(self, app):
        self.assertIs(app.session_state["authenticated"], False)
        self.assertEqual(app.session_state["username"], "")
        self.assertEqual(len(app.text), 0)
        self.assertEqual(len(app.dataframe), 0)
        self.assertEqual([button.label for button in app.button], ["Log in", "Create account"])

    def contents(self):
        with closing(sqlite3.connect(self.path)) as conn:
            users = conn.execute("SELECT * FROM users ORDER BY id").fetchall()
            records = conn.execute("SELECT rowid, * FROM records ORDER BY rowid").fetchall()
        return users, records

    @contextmanager
    def tracked_connections(self, authorizer=None):
        opened = []
        real_connect = sqlite3.connect

        def track(*args, **kwargs):
            self.assertIs(kwargs.get("uri"), True)
            self.assertEqual(kwargs.get("timeout"), 10)
            # AppTest opens on its script thread; inspect closure on the test thread.
            kwargs["check_same_thread"] = False
            conn = real_connect(*args, **kwargs)
            self.addCleanup(conn.close)
            self.assertIsNone(conn.row_factory)
            self.assertEqual(conn.isolation_level, "")
            if authorizer is not None:
                conn.set_authorizer(authorizer)
            opened.append((args[0], conn))
            return conn

        with patch("sqlite3.connect", side_effect=track):
            yield opened
        for _, conn in opened:
            with self.assertRaisesRegex(sqlite3.ProgrammingError, "closed"):
                conn.execute("SELECT 1")

    def test_logged_out_form_has_distinct_keys_and_masked_passwords(self):
        app = self.new_app()
        self.assert_logged_out(app)
        self.assertEqual([item.key for item in app.text_input], [
            "login_username", "login_password", "register_username",
            "register_password", "register_confirm_password",
        ])
        self.assertEqual([item.label for item in app.text_input], [
            "Username", "Password", "Username", "Password", "Confirm password",
        ])
        self.assertEqual(app.subheader[0].value, "Create account")
        for key in ("register_password", "register_confirm_password"):
            self.assertEqual(app.text_input(key=key).proto.type, TextInput.PASSWORD)
        self.assertTrue(any("at least 8 characters" in item.value
                            and "at most 72 UTF-8 bytes" in item.value
                            for item in app.markdown))

    def test_startup_and_unsubmitted_form_do_not_register_or_open_database(self):
        before = self.path.read_bytes()
        with patch("app_model.users.register_user", wraps=register_user) as register:
            with patch("sqlite3.connect", wraps=sqlite3.connect) as connect:
                app = self.new_app()
                app.text_input(key="register_username").input("NewStudent")
                app.text_input(key="register_password").input(self.password)
                app.text_input(key="register_confirm_password").input(self.password)
                app.run()
                app.run()
                register.assert_not_called()
                connect.assert_not_called()
        self.assert_logged_out(app)
        self.assertTrue(self.path.read_bytes() == before)

    def test_success_creates_hashed_ordinary_user_then_real_login_works(self):
        users_before, records_before = self.contents()
        with self.tracked_connections() as opened:
            app = self.submit(self.new_app(), "  NewStudent  ", self.password)
            self.assertEqual(app.success[0].value, "Registered. You can log in now.")
            self.assertEqual(len(app.error), 0)
            self.assertEqual([uri for uri, _ in opened], [self.path.as_uri() + "?mode=rw"])
        users, records = self.contents()
        self.assertEqual(len(users), len(users_before) + 1)
        # Avoid disclosing stored values if an assertion fails.
        self.assertTrue(users[:-1] == users_before)
        self.assertEqual(records, records_before)
        self.assertEqual(users[-1][1], "NewStudent")
        self.assertEqual(users[-1][3], "user")
        self.assertTrue(users[-1][2] != self.password)
        self.assertTrue(is_valid_hash(self.password, users[-1][2]))

        after_registration = self.path.read_bytes()
        with self.tracked_connections() as opened:
            app.text_input(key="login_username").input("NewStudent")
            app.text_input(key="login_password").input(self.password)
            app.button(key="login_submit").click().run()
            self.assertEqual(len(app.exception), 0)
            self.assertIs(app.session_state["authenticated"], True)
            self.assertEqual(app.session_state["username"], "NewStudent")
            self.assertEqual(app.text[0].value, "Welcome, NewStudent!")
            self.assertEqual(len(app.dataframe[0].value), 2)
            self.assertEqual(len(app.text_input), 0)
            self.assertEqual([button.label for button in app.button], ["Log out"])
            self.assertEqual([uri for uri, _ in opened], [self.path.as_uri() + "?mode=ro"])
        self.assertTrue(self.path.read_bytes() == after_registration)
        state = app.session_state.to_dict()
        self.assertFalse(any(isinstance(value, str) and value == self.password
                             for value in state.values()))

    def test_confirmation_mismatch_is_rejected_before_database_access(self):
        before = self.path.read_bytes()
        with patch("app_model.users.register_user", wraps=register_user) as register:
            with patch("sqlite3.connect", wraps=sqlite3.connect) as connect:
                app = self.submit(self.new_app(), "NewStudent", self.password,
                                  confirmation=secrets.token_urlsafe(18))
                register.assert_not_called()
                connect.assert_not_called()
        self.assertIn("Passwords do not match", app.error[0].value)
        self.assertEqual(len(app.success), 0)
        self.assertTrue(self.path.read_bytes() == before)

    def test_invalid_inputs_use_model_validation_and_close_connections(self):
        invalid_username = "Username cannot be empty or contain commas or line breaks."
        cases = [
            ("", self.password, invalid_username),
            ("   ", self.password, invalid_username),
            ("Bad,Name", self.password, invalid_username),
            ("NewStudent", "", "Password must be at least 8 characters."),
            ("NewStudent", self.password[:7], "Password must be at least 8 characters."),
            ("NewStudent", secrets.token_urlsafe(55), "Password must be at most 72 UTF-8 bytes."),
            ("NewStudent", chr(233) * 37, "Password must be at most 72 UTF-8 bytes."),
        ]
        before = self.path.read_bytes()
        for index, (username, password, message) in enumerate(cases):
            with self.subTest(case=index):
                with self.tracked_connections() as opened:
                    app = self.submit(self.new_app(), username, password)
                self.assertEqual(len(opened), 1)
                self.assertEqual(app.error[0].value, message)
                self.assertEqual(len(app.success), 0)
                self.assertTrue(self.path.read_bytes() == before)

    def test_exact_password_length_and_utf8_byte_boundaries_are_accepted(self):
        for index, password in enumerate((self.password[:8], chr(233) * 36)):
            with self.subTest(case=index):
                username = f"BoundaryStudent{index}"
                app = self.submit(self.new_app(), username, password)
                self.assertEqual(app.success[0].value, "Registered. You can log in now.")
                users, _ = self.contents()
                account = next(row for row in users if row[1] == username)
                self.assertTrue(is_valid_hash(password, account[2]))

    def test_duplicate_usernames_ignore_case_and_preserve_existing_accounts(self):
        before = self.path.read_bytes()
        for index, username in enumerate(("Student", "student", "  STUDENT  ")):
            with self.subTest(case=index):
                with self.tracked_connections() as opened:
                    app = self.submit(self.new_app(), username, self.password)
                self.assertEqual(len(opened), 1)
                self.assertEqual(app.error[0].value, "That username is already taken.")
                self.assertEqual(len(app.success), 0)
                self.assertTrue(self.path.read_bytes() == before)

    def test_reruns_after_success_do_not_create_additional_accounts(self):
        with patch("app_model.users.register_user", wraps=register_user) as register:
            app = self.submit(self.new_app(), "NewStudent", self.password)
            after_registration = self.path.read_bytes()
            with patch("sqlite3.connect", wraps=sqlite3.connect) as connect:
                app.run()
                app.run()
                connect.assert_not_called()
            self.assertEqual(register.call_count, 1)
        self.assert_logged_out(app)
        self.assertEqual(len(self.contents()[0]), 2)
        self.assertTrue(self.path.read_bytes() == after_registration)

    def test_missing_database_does_not_create_file_or_parent_directory(self):
        missing = self.folder / "missing" / "app.db"
        before = self.path.read_bytes()
        with patch.dict(os.environ, {"CST1510_DB_PATH": str(missing)}):
            with patch("sqlite3.connect", wraps=sqlite3.connect) as connect:
                app = self.submit(self.new_app(), "NewStudent", self.password)
                connect.assert_not_called()
            self.assertIn("database is missing", app.error[0].value)
            self.assertFalse(missing.exists())
            self.assertFalse(missing.parent.exists())
        self.assertTrue(self.path.read_bytes() == before)

    def test_unavailable_database_reports_safe_error_without_authentication(self):
        before = self.path.read_bytes()
        for error_type in (sqlite3.OperationalError, PermissionError):
            with self.subTest(error_type=error_type.__name__):
                with patch("sqlite3.connect", side_effect=error_type("private diagnostic")):
                    app = self.submit(self.new_app(), "NewStudent", self.password)
                self.assertIn("database is unavailable", app.error[0].value)
                self.assertNotIn("private diagnostic", app.error[0].value)
                self.assertEqual(len(app.success), 0)
        self.assertTrue(self.path.read_bytes() == before)

    def test_corrupt_database_reports_error_and_remains_unchanged(self):
        corrupt = self.folder / "corrupt.db"
        corrupt.write_bytes(b"Not a SQLite database.")
        before = corrupt.read_bytes()
        with patch.dict(os.environ, {"CST1510_DB_PATH": str(corrupt)}):
            with self.tracked_connections() as opened:
                app = self.submit(self.new_app(), "NewStudent", self.password)
            self.assertEqual(len(opened), 1)
            self.assertIn("database is unavailable", app.error[0].value)
        self.assertTrue(corrupt.read_bytes() == before)

    def test_missing_schema_does_not_initialise_tables(self):
        empty = self.folder / "empty.db"
        empty.touch()
        before = empty.read_bytes()
        with patch.dict(os.environ, {"CST1510_DB_PATH": str(empty)}):
            with self.tracked_connections() as opened:
                app = self.submit(self.new_app(), "NewStudent", self.password)
            self.assertEqual(len(opened), 1)
            self.assertIn("database is unavailable", app.error[0].value)
        with closing(sqlite3.connect(empty)) as conn:
            self.assertEqual(conn.execute("SELECT name FROM sqlite_master").fetchall(), [])
        self.assertTrue(empty.read_bytes() == before)

    def test_sql_write_failure_closes_connection_and_preserves_data(self):
        before = self.path.read_bytes()

        def deny_account_insert(action, table, column, database, source):
            if action == sqlite3.SQLITE_INSERT and table == "users":
                return sqlite3.SQLITE_DENY
            return sqlite3.SQLITE_OK

        with self.tracked_connections(authorizer=deny_account_insert) as opened:
            app = self.submit(self.new_app(), "NewStudent", self.password)
        self.assertEqual(len(opened), 1)
        self.assertIn("database is unavailable", app.error[0].value)
        self.assertEqual(len(app.success), 0)
        self.assertTrue(self.path.read_bytes() == before)
