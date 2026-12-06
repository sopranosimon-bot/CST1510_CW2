"""Protected CRUD checks using real model functions and temporary databases."""

import os
import secrets
import sqlite3
import tempfile
import unittest
from contextlib import ExitStack, closing, contextmanager
from pathlib import Path
from unittest.mock import patch

import pandas as pd
from streamlit.testing.v1 import AppTest

from app_model.db import connect_database
from app_model.records import COLUMNS, add_record, delete_record, get_all_records, update_record
from app_model.schema import create_user_table
from app_model.users import add_user, generate_hash
from app_view import manage
from tests.helpers import record

APP = Path(__file__).resolve().parents[1] / "main.py"


class StreamlitManagementChecks(unittest.TestCase):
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
            add_user(conn, "Student", self.hashed)  # Ordinary users manage shared data.
            identifiers = []
            for day in range(1, 6):
                identifiers.append(add_record(conn, record(
                    time=f"2026-01-0{day} 10:00:00", place="Shared place",
                    mag=float(day), depth_km=day + 0.5, significance=day * 10,
                )))
            delete_record(conn, identifiers[1])
            delete_record(conn, identifiers[3])
        self.ids = [identifiers[0], identifiers[2], identifiers[4]]
        environment = patch.dict(os.environ, {"CST1510_DB_PATH": str(self.path)})
        environment.start()
        self.addCleanup(environment.stop)

    def new_app(self):
        app = AppTest.from_file(APP, default_timeout=10).run()
        self.assert_no_exception(app)
        return app

    def login(self, app=None):
        app = self.new_app() if app is None else app
        app.text_input(key="login_username").input("Student")
        app.text_input(key="login_password").input(self.password)
        app.button(key="login_submit").click().run()
        self.assert_no_exception(app)
        self.assertEqual(app.radio(key="app_view").value, "Explore earthquakes")
        return app

    def management(self):
        app = self.login()
        app.radio(key="app_view").set_value("Manage records").run()
        self.assert_no_exception(app)
        self.assertIs(app.session_state["authenticated"], True)
        return app

    def assert_no_exception(self, app):
        self.assertEqual(len(app.exception), 0)

    def read_records(self):
        with closing(sqlite3.connect(self.path)) as conn:
            return get_all_records(conn)

    def read_accounts(self):
        with closing(sqlite3.connect(self.path)) as conn:
            return conn.execute("SELECT * FROM users ORDER BY id").fetchall()

    def fill_add(self, app, **changes):
        values = record(time="2026-02-03 12:30:00", place="New location", mag=4.7,
                        depth_km=12.25, significance=123, tsunami=1)
        values.update(changes)
        for column in ("time", "place", "mag_type"):
            app.text_input(key=f"manage_add_{column}").input(values[column])
        for column in ("mag", "depth_km", "significance"):
            app.number_input(key=f"manage_add_{column}").set_value(values[column])
        app.selectbox(key="manage_add_tsunami").select(values["tsunami"])
        return values

    def select(self, app, row_id, column="mag"):
        app.selectbox(key="manage_row_id").select(row_id).run()
        app.selectbox(key="manage_field").select(column).run()
        self.assert_no_exception(app)

    @contextmanager
    def mutation_spies(self):
        with ExitStack() as stack:
            spies = {
                name: stack.enter_context(patch.object(manage, name, wraps=getattr(manage, name)))
                for name in ("add_record", "update_record", "delete_record")
            }
            yield spies

    @contextmanager
    def tracked_connections(self, authorizer=None):
        opened = []
        real_connect = sqlite3.connect

        def connect(*args, **kwargs):
            self.assertIs(kwargs.get("uri"), True)
            self.assertEqual(kwargs.get("timeout"), 10)
            kwargs["check_same_thread"] = False  # Inspect closure across AppTest threads.
            conn = real_connect(*args, **kwargs)
            self.addCleanup(conn.close)
            self.assertIsNone(conn.row_factory)
            self.assertEqual(conn.isolation_level, "")
            mode = args[0].rsplit("?mode=", 1)[1]
            self.assertIn(mode, ("ro", "rw"))
            if mode == "ro":
                with self.assertRaises(sqlite3.OperationalError):
                    conn.execute("UPDATE records SET mag = mag")
            elif authorizer is not None:
                conn.set_authorizer(authorizer)
            opened.append((mode, conn))
            return conn

        with patch("sqlite3.connect", side_effect=connect):
            yield opened
        for _, conn in opened:
            with self.assertRaisesRegex(sqlite3.ProgrammingError, "closed"):
                conn.execute("SELECT 1")

    def test_logged_out_page_and_direct_handlers_block_reads_and_writes(self):
        calls = ("show_management()", "submit_add()", "submit_edit(1, 'mag')", "submit_delete(1)")
        before = self.path.read_bytes()
        with self.mutation_spies() as spies:
            with patch.object(manage, "get_all_records", wraps=get_all_records) as reader:
                with patch("sqlite3.connect", wraps=sqlite3.connect) as connect:
                    app = self.new_app()
                    self.assertEqual(len(app.radio), 0)
                    for expression in calls:
                        with self.subTest(handler=expression):
                            direct = AppTest.from_string(
                                "from app_view import manage\nmanage." + expression
                                + '\nimport streamlit as st\nst.text("Protected marker")\n',
                                default_timeout=10,
                            ).run()
                            self.assert_no_exception(direct)
                            self.assertIs(direct.session_state["authenticated"], False)
                            self.assertEqual(len(direct.text), 0)
                    connect.assert_not_called()
                reader.assert_not_called()
            for spy in spies.values():
                spy.assert_not_called()
        self.assertTrue(self.path.read_bytes() == before)

    def test_expired_session_is_rechecked_before_form_write(self):
        app = self.management()
        before = self.path.read_bytes()
        self.fill_add(app)
        app.session_state["authenticated"] = False
        with self.mutation_spies() as spies:
            with patch("sqlite3.connect", wraps=sqlite3.connect) as connect:
                app.button(key="manage_add_submit").click().run()
                connect.assert_not_called()
            for spy in spies.values():
                spy.assert_not_called()
        self.assert_no_exception(app)
        self.assertIs(app.session_state["authenticated"], False)
        self.assertEqual(len(app.dataframe), 0)
        self.assertEqual(len(app.radio), 0)
        self.assertTrue(self.path.read_bytes() == before)

    def test_view_and_unsubmitted_inputs_never_mutate_records(self):
        before = self.path.read_bytes()
        with self.mutation_spies() as spies:
            app = self.management()
            self.fill_add(app)
            app.run()
            app.run()
            for spy in spies.values():
                spy.assert_not_called()
        self.assert_no_exception(app)
        self.assertTrue(self.path.read_bytes() == before)

    def test_add_persists_one_record_and_reruns_do_not_repeat_it(self):
        app = self.management()
        before = self.read_records()
        accounts = self.read_accounts()
        values = self.fill_add(app)
        with self.mutation_spies() as spies:
            app.button(key="manage_add_submit").click().run()
            self.assert_no_exception(app)
            after = self.read_records()
            new_ids = set(after.row_id) - set(before.row_id)
            self.assertEqual(len(new_ids), 1)
            new_id = int(new_ids.pop())
            self.assertIn(f"Added record {new_id}.", [item.value for item in app.success])
            self.assertEqual(after.loc[after.row_id == new_id, COLUMNS].to_dict("records"), [values])
            pd.testing.assert_frame_equal(after.loc[after.row_id != new_id], before)
            pd.testing.assert_frame_equal(app.dataframe[0].value, after)
            app.run()
            app.run()
            self.assertEqual(spies["add_record"].call_count, 1)
            spies["update_record"].assert_not_called()
            spies["delete_record"].assert_not_called()
        self.assertEqual(len(self.read_records()), len(before) + 1)
        self.assertTrue(self.read_accounts() == accounts)

    def test_invalid_adds_preserve_data_and_report_model_validation(self):
        app = self.management()
        before = self.path.read_bytes()
        for changes in ({"time": "invalid time"}, {"place": ""}, {"mag_type": "   "}):
            with self.subTest(field=next(iter(changes))):
                self.fill_add(app, **changes)
                app.button(key="manage_add_submit").click().run()
                self.assert_no_exception(app)
                self.assertEqual(len(app.error), 1)
                self.assertFalse(any(item.value.startswith("Added record") for item in app.success))
                self.assertTrue(self.path.read_bytes() == before)

    def test_selector_uses_real_gapped_ids_and_distinguishes_duplicate_places(self):
        app = self.management()
        selector = app.selectbox(key="manage_row_id")
        self.assertEqual(self.ids, [1, 3, 5])
        self.assertEqual(len(selector.options), len(set(selector.options)))
        for row_id in self.ids:
            app.selectbox(key="manage_row_id").select(row_id).run()
            selected = app.selectbox(key="manage_row_id").value
            self.assertIs(type(selected), int)
            self.assertEqual(selected, row_id)
            self.assertEqual(app.table[0].value.row_id.tolist(), [row_id])
            self.assertTrue(any(label.startswith(f"{row_id} | ") and "Shared place" in label
                                for label in app.selectbox(key="manage_row_id").options))
        self.assertEqual(app.selectbox(key="manage_field").options, COLUMNS)

    def test_edit_updates_one_field_of_the_selected_id_and_persists(self):
        app = self.management()
        target = self.ids[-1]
        self.select(app, target, "mag")
        before = self.read_records()
        with self.mutation_spies() as spies:
            app.text_input(key="manage_edit_value").input("6.7")
            app.button(key="manage_edit_submit").click().run()
            self.assert_no_exception(app)
            expected = before.copy()
            expected.loc[expected.row_id == target, "mag"] = 6.7
            pd.testing.assert_frame_equal(self.read_records(), expected)
            pd.testing.assert_frame_equal(app.dataframe[0].value, expected)
            self.assertEqual(app.text_input(key="manage_edit_value").value, "6.7")
            self.assertIn(f"Updated mag for record {target}.", [item.value for item in app.success])
            app.run()
            self.assertEqual(spies["update_record"].call_count, 1)
            self.assertEqual(spies["update_record"].call_args.args[1:], (target, "mag", "6.7"))
            spies["add_record"].assert_not_called()
            spies["delete_record"].assert_not_called()

    def test_invalid_edits_do_not_truncate_or_replace_values(self):
        app = self.management()
        before = self.path.read_bytes()
        for column, value in (("significance", "1.5"), ("tsunami", "2"), ("mag", "nan"),
                              ("depth_km", "inf"), ("time", "invalid"), ("place", "")):
            with self.subTest(column=column):
                self.select(app, self.ids[-1], column)
                app.text_input(key="manage_edit_value").input(value)
                app.button(key="manage_edit_submit").click().run()
                self.assert_no_exception(app)
                self.assertEqual(len(app.error), 1)
                self.assertTrue(self.path.read_bytes() == before)

    def test_record_and_field_changes_reset_edit_input_and_confirmation(self):
        app = self.management()
        self.select(app, self.ids[0], "mag")
        app.checkbox(key="manage_delete_confirm").check().run()
        app.text_input(key="manage_edit_value").input("Discarded draft")
        app.selectbox(key="manage_row_id").select(self.ids[-1]).run()
        self.assert_no_exception(app)
        self.assertEqual(app.text_input(key="manage_edit_value").value, "5.0")
        self.assertFalse(app.checkbox(key="manage_delete_confirm").value)
        self.assertEqual(app.session_state["manage_delete_row_id"], self.ids[-1])
        app.checkbox(key="manage_delete_confirm").check().run()
        app.text_input(key="manage_edit_value").input("Another draft")
        app.selectbox(key="manage_field").select("place").run()
        self.assertEqual(app.text_input(key="manage_edit_value").value, "Shared place")
        self.assertFalse(app.checkbox(key="manage_delete_confirm").value)

    def test_successful_add_and_edit_clear_delete_confirmation(self):
        app = self.management()
        app.checkbox(key="manage_delete_confirm").check().run()
        self.fill_add(app)
        app.button(key="manage_add_submit").click().run()
        self.assert_no_exception(app)
        self.assertFalse(app.checkbox(key="manage_delete_confirm").value)
        self.select(app, self.ids[0], "mag")
        app.checkbox(key="manage_delete_confirm").check().run()
        app.text_input(key="manage_edit_value").input("4.9")
        app.button(key="manage_edit_submit").click().run()
        self.assert_no_exception(app)
        self.assertFalse(app.checkbox(key="manage_delete_confirm").value)
        self.assertEqual(app.text_input(key="manage_edit_value").value, "4.9")

    def test_delete_without_confirmation_is_blocked_in_handler(self):
        app = self.management()
        before = self.path.read_bytes()
        with self.mutation_spies() as spies:
            app.button(key="manage_delete_submit").click().run()
            spies["delete_record"].assert_not_called()
        self.assert_no_exception(app)
        self.assertIn("Confirm deletion", app.error[0].value)
        self.assertTrue(self.path.read_bytes() == before)

    def test_confirmed_delete_removes_only_selected_id_and_does_not_repeat(self):
        app = self.management()
        target = self.ids[1]
        self.select(app, target)
        before = self.read_records()
        accounts = self.read_accounts()
        with self.mutation_spies() as spies:
            app.checkbox(key="manage_delete_confirm").check().run()
            app.button(key="manage_delete_submit").click().run()
            self.assert_no_exception(app)
            expected = before.loc[before.row_id != target].reset_index(drop=True)
            pd.testing.assert_frame_equal(self.read_records(), expected)
            pd.testing.assert_frame_equal(app.dataframe[0].value, expected)
            self.assertIn(f"Deleted record {target}.", [item.value for item in app.success])
            self.assertIn(app.selectbox(key="manage_row_id").value, expected.row_id.tolist())
            self.assertFalse(app.checkbox(key="manage_delete_confirm").value)
            app.run()
            self.assertEqual(spies["delete_record"].call_count, 1)
            self.assertEqual(spies["delete_record"].call_args.args[1:], (target,))
        self.assertTrue(self.read_accounts() == accounts)

    def test_write_handlers_reject_mismatched_selection_contexts(self):
        app = self.management()
        before = self.path.read_bytes()
        with self.mutation_spies() as spies:
            app.session_state["manage_edit_context"] = (self.ids[-1], "mag")
            app.text_input(key="manage_edit_value").input("9.0")
            app.button(key="manage_edit_submit").click().run()
            self.assertTrue(any("selection changed" in item.value for item in app.warning))
            app.checkbox(key="manage_delete_confirm").check().run()
            app.session_state["manage_delete_row_id"] = self.ids[-1]
            app.button(key="manage_delete_submit").click().run()
            self.assertTrue(any("selection changed" in item.value for item in app.warning))
            spies["update_record"].assert_not_called()
            spies["delete_record"].assert_not_called()
        self.assert_no_exception(app)
        self.assertFalse(app.checkbox(key="manage_delete_confirm").value)
        self.assertTrue(self.path.read_bytes() == before)

    def test_stale_edit_and_delete_report_zero_rows_without_success(self):
        for action in ("edit", "delete"):
            with self.subTest(action=action):
                app = self.management()
                target = int(self.read_records().row_id.iloc[-1])
                self.select(app, target, "mag")
                if action == "delete":
                    app.checkbox(key="manage_delete_confirm").check().run()
                with closing(sqlite3.connect(self.path)) as conn:
                    delete_record(conn, target)
                before = self.path.read_bytes()
                if action == "edit":
                    app.text_input(key="manage_edit_value").input("8.2")
                app.button(key=f"manage_{action}_submit").click().run()
                self.assert_no_exception(app)
                self.assertTrue(any("no longer exists" in item.value for item in app.warning))
                self.assertEqual([item.value for item in app.success], ["You are logged in."])
                self.assertFalse(app.checkbox(key="manage_delete_confirm").value)
                self.assertNotEqual(app.selectbox(key="manage_row_id").value, target)
                self.assertTrue(self.path.read_bytes() == before)

    def test_empty_table_still_allows_adding_a_record(self):
        with closing(sqlite3.connect(self.path)) as conn:
            for row_id in self.ids:
                delete_record(conn, row_id)
        app = self.management()
        self.assertTrue(any("Add the first earthquake" in item.value for item in app.info))
        self.assertNotIn("manage_row_id", [item.key for item in app.selectbox])
        self.assertNotIn("manage_delete_submit", [item.key for item in app.button])
        values = self.fill_add(app)
        app.button(key="manage_add_submit").click().run()
        self.assert_no_exception(app)
        self.assertEqual(self.read_records()[COLUMNS].to_dict("records"), [values])
        self.assertEqual(len(app.dataframe[0].value), 1)

    def test_connections_close_and_only_submitted_mutations_use_rw(self):
        app = self.login()
        with self.tracked_connections() as opened:
            app.radio(key="app_view").set_value("Manage records").run()
            self.fill_add(app, time="invalid")
            app.button(key="manage_add_submit").click().run()
            self.fill_add(app)
            app.button(key="manage_add_submit").click().run()
            app.selectbox(key="manage_field").select("mag").run()
            app.text_input(key="manage_edit_value").input("4.8")
            app.button(key="manage_edit_submit").click().run()
            app.checkbox(key="manage_delete_confirm").check().run()
            app.button(key="manage_delete_submit").click().run()
        self.assert_no_exception(app)
        modes = [mode for mode, _ in opened]
        self.assertEqual(modes.count("rw"), 4)
        self.assertEqual(modes.count("ro"), 7)

    def test_missing_database_keeps_logout_and_does_not_create_files(self):
        app = self.login()
        missing = self.folder / "missing" / "app.db"
        with patch.dict(os.environ, {"CST1510_DB_PATH": str(missing)}):
            app.radio(key="app_view").set_value("Manage records").run()
            self.assert_no_exception(app)
            self.assertTrue(any("database is missing" in item.value for item in app.error))
            self.assertEqual([item.label for item in app.button], ["Log out"])
            self.assertFalse(missing.exists())
            self.assertFalse(missing.parent.exists())
            app.button(key="logout").click().run()
            self.assertIs(app.session_state["authenticated"], False)

    def test_missing_table_is_not_initialised_by_view_or_write_handler(self):
        app = self.login()
        with closing(sqlite3.connect(self.path)) as conn:
            conn.execute("DROP TABLE records")
        before = self.path.read_bytes()
        app.radio(key="app_view").set_value("Manage records").run()
        self.assert_no_exception(app)
        self.assertTrue(any("records table is missing" in item.value for item in app.error))
        direct = AppTest.from_string(
            'import streamlit as st\nfrom app_view.manage import submit_add\n'
            'st.session_state["authenticated"] = True\nsubmit_add()\n',
            default_timeout=10,
        ).run()
        self.assert_no_exception(direct)
        self.assertTrue(any("records table is missing" in item.value for item in direct.error))
        self.assertTrue(self.path.read_bytes() == before)

    def test_open_and_sql_write_failures_preserve_data_and_allow_logout(self):
        app = self.management()
        before = self.path.read_bytes()
        real_open = manage.open_existing_database

        def fail_write(mode):
            if mode == "rw":
                raise sqlite3.OperationalError("private diagnostic")
            return real_open(mode)

        self.fill_add(app)
        with patch.object(manage, "open_existing_database", side_effect=fail_write):
            app.button(key="manage_add_submit").click().run()
        self.assert_no_exception(app)
        self.assertTrue(any("could not be saved" in item.value for item in app.error))
        self.assertFalse(any("private diagnostic" in item.value for item in app.error))
        self.assertTrue(self.path.read_bytes() == before)

        def deny_record_insert(action, table, column, database, source):
            return sqlite3.SQLITE_DENY if action == sqlite3.SQLITE_INSERT and table == "records" else sqlite3.SQLITE_OK

        self.fill_add(app)
        with self.tracked_connections(authorizer=deny_record_insert):
            app.button(key="manage_add_submit").click().run()
        self.assert_no_exception(app)
        self.assertTrue(any("could not be saved" in item.value for item in app.error))
        self.assertTrue(self.path.read_bytes() == before)
        app.button(key="logout").click().run()
        self.assertIs(app.session_state["authenticated"], False)

    def test_corrupt_database_loading_is_handled_without_writes(self):
        app = self.login()
        corrupt = self.folder / "corrupt.db"
        corrupt.write_bytes(b"Not a SQLite database.")
        before = corrupt.read_bytes()
        with patch.dict(os.environ, {"CST1510_DB_PATH": str(corrupt)}):
            app.radio(key="app_view").set_value("Manage records").run()
            self.assert_no_exception(app)
            self.assertTrue(any("could not be read" in item.value for item in app.error))
            self.assertEqual([item.label for item in app.button], ["Log out"])
        self.assertTrue(corrupt.read_bytes() == before)

    def test_logout_clears_management_state_and_login_defaults_to_explorer(self):
        app = self.management()
        before = self.path.read_bytes()
        app.checkbox(key="manage_delete_confirm").check().run()
        app.text_input(key="manage_edit_value").input("Unsaved draft")
        app.button(key="logout").click().run()
        self.assert_no_exception(app)
        self.assertIs(app.session_state["authenticated"], False)
        self.assertFalse(any(key.startswith("manage_") for key in app.session_state.to_dict()))
        self.assertEqual(len(app.radio), 0)
        self.login(app)
        self.assertEqual(app.radio(key="app_view").value, "Explore earthquakes")
        self.assertTrue(self.path.read_bytes() == before)
