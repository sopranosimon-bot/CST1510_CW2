"""AppTest login checks using synthetic credentials and disposable databases."""

import os
import secrets
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from streamlit.proto.TextInput_pb2 import TextInput
from streamlit.testing.v1 import AppTest

from app_model.db import connect_database
from app_model.records import add_record
from app_model.schema import create_user_table
from app_model.users import LOGIN_FAILED, add_user, generate_hash, login_user
from tests.helpers import record

APP = Path(__file__).resolve().parents[1] / "main.py"


class StreamlitLoginChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.password = secrets.token_urlsafe(18)
        cls.hashed = generate_hash(cls.password)

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        self.path = self.folder / "app.db"
        with closing(connect_database(self.path)) as conn:
            create_user_table(conn)
            add_user(conn, "Student", self.hashed)
            add_record(conn, record(mag=4.2))
            add_record(conn, record(place="Other test location", mag=5.0))
        environment = patch.dict(os.environ, {"CST1510_DB_PATH": str(self.path)})
        environment.start()
        self.addCleanup(environment.stop)

    def new_app(self):
        app = AppTest.from_file(APP, default_timeout=10).run()
        self.assertEqual(len(app.exception), 0)
        return app

    def submit(self, app, username, password):
        app.text_input(key="login_username").input(username)
        app.text_input(key="login_password").input(password)
        app.button(key="login_submit").click().run()
        self.assertEqual(len(app.exception), 0)
        return app

    def assert_logged_out(self, app):
        self.assertIs(app.session_state["authenticated"], False)
        self.assertEqual(app.session_state["username"], "")
        self.assertEqual(len(app.success), 0)
        self.assertEqual(len(app.text), 0)
        self.assertEqual([button.label for button in app.button], ["Log in", "Create account"])

    def assert_password_cleared(self, app):
        state = app.session_state.to_dict()
        # Boolean assertions avoid including any submitted password in failures.
        self.assertTrue(state.get("login_password", "") == "")
        self.assertFalse(any(isinstance(value, str) and value == self.password
                             for value in state.values()))
        if app.text_input:
            self.assertTrue(app.text_input(key="login_password").value == "")

    def test_fresh_session_cannot_see_protected_content(self):
        app = self.new_app()
        self.assertEqual(app.title[0].value, "CST1510 Earthquake Explorer")
        self.assert_logged_out(app)
        self.assertEqual(app.text_input(key="login_password").proto.type, TextInput.PASSWORD)

    def test_authentication_only_runs_when_the_form_is_submitted(self):
        with patch("app_model.users.login_user", wraps=login_user) as authenticate:
            app = self.new_app()
            app.text_input(key="login_username").input("Student")
            app.text_input(key="login_password").input(self.password)
            app.run()
            authenticate.assert_not_called()
            self.assert_logged_out(app)
            self.submit(app, "Student", self.password)
            self.assertEqual(authenticate.call_count, 1)
            self.assertIs(app.session_state["authenticated"], True)

    def test_wrong_and_unknown_credentials_are_rejected(self):
        for username in ("Student", "Unknown"):
            with self.subTest(username=username):
                app = self.submit(self.new_app(), username, secrets.token_urlsafe(18))
                self.assert_logged_out(app)
                self.assertEqual(app.error[0].value, LOGIN_FAILED)
                self.assert_password_cleared(app)

    def test_empty_credentials_are_rejected(self):
        cases = [("", ""), ("Student", ""), ("", self.password), ("   ", self.password)]
        for index, (username, password) in enumerate(cases):
            with self.subTest(case=index):
                app = self.submit(self.new_app(), username, password)
                self.assert_logged_out(app)
                self.assertEqual(app.error[0].value, "Enter both your username and password.")
                self.assert_password_cleared(app)

    def test_valid_credentials_reach_home_without_retaining_password(self):
        app = self.submit(self.new_app(), "  Student  ", self.password)
        self.assertIs(app.session_state["authenticated"], True)
        self.assertEqual(app.session_state["username"], "Student")
        self.assertEqual(app.text[0].value, "Welcome, Student!")
        self.assertEqual(app.success[0].value, "You are logged in.")
        self.assertEqual([button.label for button in app.button], ["Log out"])
        self.assertEqual(len(app.text_input), 0)
        self.assert_password_cleared(app)
        widget_keys = {"login_username", "login_password", "login_submit", "logout", "app_view"}
        self.assertEqual(set(app.session_state.to_dict()) - widget_keys,
                         {"authenticated", "username"})

    def test_authentication_survives_an_ordinary_rerun(self):
        app = self.submit(self.new_app(), "Student", self.password)
        with patch("app_model.users.login_user", wraps=login_user) as authenticate:
            app.run()
            authenticate.assert_not_called()
        self.assertEqual(len(app.exception), 0)
        self.assertIs(app.session_state["authenticated"], True)
        self.assertEqual(app.success[0].value, "You are logged in.")
        self.assertEqual(app.text[0].value, "Welcome, Student!")

    def test_logout_removes_access_and_clears_identity(self):
        app = self.submit(self.new_app(), "Student", self.password)
        app.button(key="logout").click().run()
        self.assertEqual(len(app.exception), 0)
        self.assert_logged_out(app)
        self.assertEqual(app.text_input(key="login_username").value, "")
        self.assert_password_cleared(app)
        app.run()
        self.assert_logged_out(app)

    def test_separate_sessions_start_logged_out(self):
        first = self.submit(self.new_app(), "Student", self.password)
        second = self.new_app()
        self.assert_logged_out(second)
        first.run()
        self.assertIs(first.session_state["authenticated"], True)
        second.run()
        self.assert_logged_out(second)

    def test_missing_database_reports_problem_without_creating_a_file(self):
        missing = self.folder / "not-created" / "app.db"
        with patch.dict(os.environ, {"CST1510_DB_PATH": str(missing)}):
            with patch("sqlite3.connect", wraps=sqlite3.connect) as connect:
                app = self.submit(self.new_app(), "Student", self.password)
                connect.assert_not_called()
            self.assert_logged_out(app)
            self.assertIn("database is missing", app.error[0].value)
            self.assert_password_cleared(app)
            self.assertFalse(missing.exists())
            self.assertFalse(missing.parent.exists())

    def test_connection_failure_shows_a_safe_message(self):
        with patch("sqlite3.connect", side_effect=sqlite3.OperationalError("private diagnostic")):
            app = self.submit(self.new_app(), "Student", self.password)
        self.assert_logged_out(app)
        self.assertIn("database is unavailable", app.error[0].value)
        self.assertNotIn("private diagnostic", app.error[0].value)
        self.assert_password_cleared(app)

    def test_query_failure_closes_the_connection_and_leaves_user_logged_out(self):
        with closing(sqlite3.connect(self.path)) as conn:
            conn.execute("DROP TABLE users")
            conn.commit()
        before = self.path.read_bytes()
        opened = []
        real_connect = sqlite3.connect

        def track_connection(*args, **kwargs):
            conn = real_connect(*args, **kwargs)
            opened.append(conn)
            return conn

        with patch("sqlite3.connect", side_effect=track_connection):
            app = self.submit(self.new_app(), "Student", self.password)
        self.assert_logged_out(app)
        self.assertIn("database is unavailable", app.error[0].value)
        self.assert_password_cleared(app)
        self.assertEqual(len(opened), 1)
        with self.assertRaises(sqlite3.ProgrammingError):
            opened[0].execute("SELECT 1")
        self.assertTrue(self.path.read_bytes() == before)

    def test_connections_close_after_successful_and_rejected_login(self):
        real_connect = sqlite3.connect
        for index, password in enumerate((self.password, secrets.token_urlsafe(18))):
            with self.subTest(case=index):
                opened = []

                def track_connection(*args, **kwargs):
                    conn = real_connect(*args, **kwargs)
                    opened.append(conn)
                    return conn

                with patch("sqlite3.connect", side_effect=track_connection):
                    self.submit(self.new_app(), "Student", password)
                self.assertEqual(len(opened), 1)
                with self.assertRaises(sqlite3.ProgrammingError):
                    opened[0].execute("SELECT 1")

    def test_login_logout_and_reruns_preserve_records_and_accounts(self):
        before = self.path.read_bytes()
        app = self.submit(self.new_app(), "Student", self.password)
        app.run()
        app.button(key="logout").click().run()
        self.submit(app, "Student", secrets.token_urlsafe(18))
        self.assertTrue(self.path.read_bytes() == before,
                        "Login/logout changed the temporary database contents.")
        self.assertEqual(set(self.folder.iterdir()), {self.path})

    def test_reusable_guard_stops_a_direct_protected_script(self):
        app = AppTest.from_string(
            'import streamlit as st\n'
            'from app_model.session import require_login\n'
            'require_login()\n'
            'st.text("Protected marker")\n',
            default_timeout=10,
        ).run()
        self.assertEqual(len(app.exception), 0)
        self.assertEqual(len(app.text), 0)
        self.assertIs(app.session_state["authenticated"], False)
