"""Protected earthquake-view checks using real models and disposable data."""

import json
import os
import secrets
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import pandas as pd
from streamlit.testing.v1 import AppTest

from app_model.db import connect_database
from app_model.records import COLUMNS, add_record, get_earthquakes
from app_model.schema import create_user_table
from app_model.users import add_user, generate_hash
from tests.helpers import record

APP = Path(__file__).resolve().parents[1] / "main.py"


class StreamlitEarthquakeChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.password = secrets.token_urlsafe(18)
        cls.hashed = generate_hash(cls.password)

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        self.path = self.folder / "app.db"
        self.rows = [
            record(place="Lowland", mag=2.4, depth_km=1.5),
            record(time="2026-01-02 10:00:00", place="Shared place", mag=4.2,
                   depth_km=8.75, significance=100),
            record(time="2026-01-03 10:00:00", place="Shared place", mag=5.0,
                   depth_km=12.5, significance=200, tsunami=1),
            record(time="2026-01-04 10:00:00", place="High ridge", mag=6.1,
                   depth_km=22.0, significance=300),
        ]
        with closing(connect_database(self.path)) as conn:
            create_user_table(conn)
            add_user(conn, "Student", self.hashed)
            for values in self.rows:
                add_record(conn, values)
        environment = patch.dict(os.environ, {"CST1510_DB_PATH": str(self.path)})
        environment.start()
        self.addCleanup(environment.stop)

    def new_app(self):
        app = AppTest.from_file(APP, default_timeout=10).run()
        self.assertEqual(len(app.exception), 0)
        return app

    def login(self):
        app = self.new_app()
        app.text_input(key="login_username").input("Student")
        app.text_input(key="login_password").input(self.password)
        app.button(key="login_submit").click().run()
        self.assertEqual(len(app.exception), 0)
        self.assertIs(app.session_state["authenticated"], True)
        return app

    def replace_fixture_records(self, rows):
        with closing(connect_database(self.path)) as conn:
            with conn:
                conn.execute("DELETE FROM records")
            for values in rows:
                add_record(conn, values)

    def summaries(self, app):
        return [item.value for item in app.text if item.value.startswith("Magnitude ")]

    def assert_table(self, app, expected, total):
        self.assertEqual(len(app.exception), 0)
        self.assertEqual(app.caption[0].value,
                         f"Showing {len(expected)} of {total} earthquakes")
        self.assertEqual(len(app.dataframe), 1)
        pd.testing.assert_frame_equal(app.dataframe[0].value,
                                      pd.DataFrame(expected, columns=COLUMNS))

    def assert_selected_summary_matches_table(self, app):
        selected = app.selectbox[0].value
        table = app.dataframe[0].value
        self.assertIs(type(selected), int)
        self.assertIn(selected, range(len(table)))
        row = table.iloc[selected]
        self.assertEqual(self.summaries(app),
                         [f"Magnitude {row['mag']} earthquake at {row['place']}"])

    def assert_loading_error_keeps_home(self, app):
        self.assertEqual(len(app.exception), 0)
        self.assertEqual(len(app.error), 1)
        self.assertEqual(app.text[0].value, "Welcome, Student!")
        self.assertEqual(app.success[0].value, "You are logged in.")
        self.assertEqual([button.label for button in app.button], ["Log out"])
        self.assertEqual(len(app.caption), 0)
        self.assertEqual(len(app.dataframe), 0)
        self.assertEqual(len(app.selectbox), 0)
        self.assertEqual(self.summaries(app), [])

    def test_logged_out_cannot_query_or_see_earthquakes(self):
        with patch("app_model.records.get_earthquakes", wraps=get_earthquakes) as reader:
            app = self.new_app()
            app.text_input(key="login_username").input("Student")
            app.text_input(key="login_password").input(secrets.token_urlsafe(18))
            app.button(key="login_submit").click().run()
            reader.assert_not_called()
        self.assertIs(app.session_state["authenticated"], False)
        self.assertEqual(len(app.number_input), 0)
        self.assertEqual(len(app.selectbox), 0)
        self.assertEqual(len(app.dataframe), 0)
        self.assertEqual(len(app.caption), 0)
        self.assertEqual(self.summaries(app), [])

    def test_login_displays_numeric_seven_column_table_and_counts(self):
        with patch("app_model.records.get_earthquakes", wraps=get_earthquakes) as reader:
            app = self.login()
            self.assertEqual(reader.call_count, 1)
        self.assert_table(app, self.rows[1:], 4)
        self.assertEqual(list(app.dataframe[0].value.columns), COLUMNS)
        self.assertTrue(json.loads(app.dataframe[0].proto.columns)["_index"]["hidden"])
        for name in ("mag", "depth_km"):
            self.assertTrue(pd.api.types.is_float_dtype(app.dataframe[0].value[name]))
        for name in ("significance", "tsunami"):
            self.assertTrue(pd.api.types.is_integer_dtype(app.dataframe[0].value[name]))
        self.assertEqual(app.number_input[0].label, "Minimum magnitude")
        self.assertIs(type(app.number_input[0].value), float)
        self.assertEqual(app.number_input[0].value, 2.5)
        self.assertEqual(app.number_input[0].proto.step, 0.1)

    def test_magnitude_boundary_is_inclusive(self):
        app = self.login()
        app.number_input[0].set_value(4.2).run()
        self.assert_table(app, self.rows[1:], 4)
        app.number_input[0].set_value(4.3).run()
        self.assert_table(app, self.rows[2:], 4)

    def test_threshold_can_be_outside_current_data_range(self):
        app = self.login()
        app.number_input[0].set_value(-100.0).run()
        self.assert_table(app, self.rows, 4)
        app.number_input[0].set_value(100.0).run()
        self.assertEqual(len(app.exception), 0)
        self.assertEqual(app.caption[0].value, "Showing 0 of 4 earthquakes")
        self.assertEqual(len(app.selectbox), 0)

    def test_selecting_records_uses_their_own_summaries(self):
        app = self.login()
        for position in range(3):
            app.selectbox[0].select(position).run()
            self.assertEqual(len(app.exception), 0)
            self.assertEqual(app.selectbox[0].value, position)
            self.assert_selected_summary_matches_table(app)

    def test_changed_filter_cannot_keep_invalid_selection_or_stale_summary(self):
        app = self.login()
        app.selectbox[0].select(2).run()
        app.number_input[0].set_value(5.0).run()
        self.assert_table(app, self.rows[2:], 4)
        self.assert_selected_summary_matches_table(app)
        app.number_input[0].set_value(2.5).run()
        app.selectbox[0].select(0).run()
        removed_summary = self.summaries(app)[0]
        app.number_input[0].set_value(6.1).run()
        self.assert_table(app, self.rows[3:], 4)
        self.assert_selected_summary_matches_table(app)
        self.assertNotIn(removed_summary, self.summaries(app))

    def test_duplicate_places_have_distinct_options(self):
        app = self.login()
        labels = app.selectbox[0].options
        self.assertEqual(len(labels), len(set(labels)))
        for position, row in enumerate(self.rows[1:]):
            self.assertIn(str(position + 1), labels[position])
            self.assertIn(row["time"], labels[position])
            self.assertIn(row["place"], labels[position])
        first = self.summaries(app)[0]
        app.selectbox[0].select(1).run()
        self.assert_selected_summary_matches_table(app)
        self.assertNotEqual(self.summaries(app)[0], first)

    def test_empty_data_has_clear_message_and_no_selector(self):
        self.replace_fixture_records([])
        before = self.path.read_bytes()
        app = self.login()
        self.assertEqual(app.caption[0].value, "Showing 0 of 0 earthquakes")
        self.assertEqual(app.info[0].value, "No earthquake records are available.")
        self.assertEqual(len(app.error), 0)
        self.assertEqual(len(app.selectbox), 0)
        self.assertEqual(self.summaries(app), [])
        self.assertTrue(self.path.read_bytes() == before)

    def test_no_matches_remove_previous_summary_and_selector(self):
        app = self.login()
        self.assertEqual(len(self.summaries(app)), 1)
        app.number_input[0].set_value(100.0).run()
        self.assertEqual(len(app.exception), 0)
        self.assertEqual(app.caption[0].value, "Showing 0 of 4 earthquakes")
        self.assertEqual(app.info[0].value, "No earthquakes meet the selected threshold.")
        self.assertEqual(len(app.selectbox), 0)
        self.assertEqual(len(app.dataframe), 0)
        self.assertEqual(self.summaries(app), [])
        app.number_input[0].set_value(4.2).run()
        self.assert_table(app, self.rows[1:], 4)
        self.assert_selected_summary_matches_table(app)

    def test_single_record_is_supported(self):
        self.replace_fixture_records([self.rows[1]])
        app = self.login()
        self.assert_table(app, [self.rows[1]], 1)
        app.number_input[0].set_value(4.2).run()
        self.assert_table(app, [self.rows[1]], 1)
        self.assert_selected_summary_matches_table(app)
        app.number_input[0].set_value(4.3).run()
        self.assertEqual(len(app.exception), 0)
        self.assertEqual(app.caption[0].value, "Showing 0 of 1 earthquakes")
        self.assertEqual(len(app.selectbox), 0)

    def test_identical_magnitudes_do_not_set_invalid_widget_bounds(self):
        rows = [dict(row, mag=4.2) for row in self.rows]
        self.replace_fixture_records(rows)
        app = self.login()
        app.number_input[0].set_value(4.2).run()
        self.assert_table(app, rows, 4)
        app.number_input[0].set_value(4.3).run()
        self.assertEqual(len(app.exception), 0)
        self.assertEqual(app.caption[0].value, "Showing 0 of 4 earthquakes")

    def test_missing_database_reports_error_and_still_allows_logout(self):
        app = self.login()
        missing = self.folder / "missing" / "app.db"
        with patch.dict(os.environ, {"CST1510_DB_PATH": str(missing)}):
            app.run()
            self.assert_loading_error_keeps_home(app)
            self.assertIn("database is missing", app.error[0].value)
            self.assertFalse(missing.exists())
            self.assertFalse(missing.parent.exists())
            app.button(key="logout").click().run()
            self.assertIs(app.session_state["authenticated"], False)
            self.assertEqual([button.label for button in app.button], ["Log in", "Create account"])
            self.assertFalse(missing.exists())

    def test_unreadable_database_is_not_an_empty_result(self):
        app = self.login()
        corrupt = self.folder / "corrupt.db"
        corrupt.write_bytes(b"This is not a SQLite database.")
        before = corrupt.read_bytes()
        with patch.dict(os.environ, {"CST1510_DB_PATH": str(corrupt)}):
            app.run()
            self.assert_loading_error_keeps_home(app)
            self.assertIn("could not be read", app.error[0].value)
        self.assertTrue(corrupt.read_bytes() == before)

    def test_invalid_record_values_are_not_silently_skipped(self):
        app = self.login()
        with closing(connect_database(self.path)) as conn:
            with conn:
                conn.execute("UPDATE records SET significance = ? WHERE rowid = ?", (1.5, 1))
        before = self.path.read_bytes()
        app.run()
        self.assert_loading_error_keeps_home(app)
        self.assertIn("records are invalid", app.error[0].value)
        self.assertTrue(self.path.read_bytes() == before)

    def test_missing_records_table_has_setup_message(self):
        app = self.login()
        with closing(connect_database(self.path)) as conn:
            with conn:
                conn.execute("DROP TABLE records")
        before = self.path.read_bytes()
        app.run()
        self.assert_loading_error_keeps_home(app)
        self.assertIn("records table is missing", app.error[0].value)
        self.assertTrue(self.path.read_bytes() == before)

    def test_invalid_schema_has_validation_message(self):
        app = self.login()
        with closing(connect_database(self.path)) as conn:
            with conn:
                conn.execute("DROP TABLE records")
                conn.execute("CREATE TABLE records (place TEXT)")
                conn.execute("INSERT INTO records VALUES (?)", ("Incomplete fixture",))
        before = self.path.read_bytes()
        app.run()
        self.assert_loading_error_keeps_home(app)
        self.assertIn("records are invalid", app.error[0].value)
        self.assertTrue(self.path.read_bytes() == before)

    def test_pandas_database_errors_close_connection_and_keep_logout(self):
        app = self.login()
        before = self.path.read_bytes()
        opened = []
        real_connect = sqlite3.connect

        def deny_record_reads(action, table, column, database, source):
            return sqlite3.SQLITE_DENY if action == sqlite3.SQLITE_READ and table == "records" else sqlite3.SQLITE_OK

        def restricted_connection(*args, **kwargs):
            # AppTest opens on its script thread; inspect/clean up on the test thread.
            kwargs["check_same_thread"] = False
            conn = real_connect(*args, **kwargs)
            self.addCleanup(conn.close)
            conn.set_authorizer(deny_record_reads)
            opened.append(conn)
            return conn

        with patch("sqlite3.connect", side_effect=restricted_connection):
            app.run()
        self.assert_loading_error_keeps_home(app)
        self.assertIn("could not be read", app.error[0].value)
        self.assertEqual(len(opened), 1)
        with self.assertRaises(sqlite3.ProgrammingError):
            opened[0].execute("SELECT 1")
        self.assertTrue(self.path.read_bytes() == before)

    def test_view_connections_are_read_only_closed_and_preserve_database(self):
        app = self.login()
        before = self.path.read_bytes()
        opened = []
        real_connect = sqlite3.connect

        def read_only_connection(*args, **kwargs):
            # This makes the later closed-connection check independent of thread checks.
            kwargs["check_same_thread"] = False
            conn = real_connect(*args, **kwargs)
            self.addCleanup(conn.close)
            opened.append(conn)
            with self.assertRaises(sqlite3.OperationalError):
                conn.execute("UPDATE records SET mag = mag")
            return conn

        with patch("sqlite3.connect", side_effect=read_only_connection):
            app.run()
            app.selectbox[0].select(1).run()
            app.number_input[0].set_value(5.0).run()
        self.assertEqual(len(app.exception), 0)
        self.assertEqual(len(opened), 3)
        for conn in opened:
            with self.assertRaises(sqlite3.ProgrammingError):
                conn.execute("SELECT 1")
        self.assertTrue(self.path.read_bytes() == before)
        self.assertEqual(set(self.folder.iterdir()), {self.path})

    def test_logout_blocks_further_queries(self):
        app = self.login()
        with patch("app_model.records.get_earthquakes", wraps=get_earthquakes) as reader:
            app.button(key="logout").click().run()
            app.run()
            reader.assert_not_called()
        self.assertEqual(len(app.exception), 0)
        self.assertIs(app.session_state["authenticated"], False)
        self.assertEqual(len(app.dataframe), 0)
        self.assertEqual(len(app.selectbox), 0)
        self.assertEqual(len(app.number_input), 0)
        self.assertEqual(self.summaries(app), [])
