"""Dashboard calculations and actual chart payloads, using disposable databases."""

import json
import math
import os
import secrets
import sqlite3
import statistics
import tempfile
import unittest
from contextlib import closing, contextmanager
from pathlib import Path
from unittest.mock import patch

import pandas as pd
from streamlit import dataframe_util
from streamlit.testing.v1 import AppTest

from app_model.db import connect_database
from app_model.records import add_record, delete_record, get_earthquakes, update_record
from app_model.schema import create_user_table
from app_model.users import add_user, generate_hash
from app_view import dashboard
from tests.helpers import record

APP = Path(__file__).resolve().parents[1] / "main.py"


class MagnitudeDistributionChecks(unittest.TestCase):
    def test_boundaries_extrema_and_negative_values_are_counted_once_in_numeric_order(self):
        table = pd.DataFrame({"mag": [
            math.nextafter(-1.0, -math.inf), -1.0, math.nextafter(0.0, -math.inf),
            0.0, math.nextafter(1.0, -math.inf), 1.0, 2.0, 10.0,
        ]})
        before = table.copy()
        bands = dashboard.magnitude_distribution(table)
        self.assertEqual(bands.to_dict("list"), {
            "Magnitude band": ["-2 <= M < -1", "-1 <= M < 0", "0 <= M < 1",
                               "1 <= M < 2", "2 <= M < 3", "10 <= M < 11"],
            "Earthquakes": [1, 2, 2, 1, 1, 1],
        })
        self.assertEqual(int(bands.Earthquakes.sum()), len(table))
        self.assertTrue(pd.api.types.is_integer_dtype(bands.Earthquakes))
        pd.testing.assert_frame_equal(table, before)


class StreamlitDashboardChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.password = secrets.token_urlsafe(18)
        cls.hashed = generate_hash(cls.password)

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        self.path = self.folder / "app.db"
        pairs = [(2.4, 100.0), (2.5, 1.0), (3.0, 4.0), (3.2, 8.0),
                 (4.0, 16.0), (4.0, 16.0), (5.0, 30.0), (10.0, 50.0)]
        self.rows = [record(time=f"2026-01-0{index + 1} 10:00:00", mag=mag, depth_km=depth)
                     for index, (mag, depth) in enumerate(pairs)]
        with closing(connect_database(self.path)) as conn:
            create_user_table(conn)
            add_user(conn, "Student", self.hashed)
            self.ids = [add_record(conn, row) for row in self.rows]
        environment = patch.dict(os.environ, {"CST1510_DB_PATH": str(self.path)})
        environment.start()
        self.addCleanup(environment.stop)

    def login(self):
        app = AppTest.from_file(APP, default_timeout=10).run()
        app.text_input(key="login_username").input("Student")
        app.text_input(key="login_password").input(self.password)
        app.button(key="login_submit").click().run()
        self.assertEqual(len(app.exception), 0)
        self.assertEqual(app.radio(key="app_view").value, "Explore earthquakes")
        return app

    def dashboard(self):
        app = self.login()
        app.radio(key="app_view").set_value("Dashboard").run()
        self.assertEqual(len(app.exception), 0)
        return app

    def chart_data(self, app):
        charts = app.get("vega_lite_chart")
        self.assertEqual(len(charts), 2)
        result = []
        for chart in charts:
            spec = json.loads(chart.proto.spec)
            dataset = next(item for item in chart.proto.datasets
                           if item.name == spec["data"]["name"])
            frame = dataframe_util.convert_arrow_bytes_to_pandas_df(dataset.data.data)
            result.append((frame, spec))
        return result

    def assert_dashboard(self, app, expected, total):
        self.assertEqual(len(app.exception), 0)
        self.assertEqual(len(app.error), 0)
        metrics = {item.label: item.value for item in app.metric}
        self.assertEqual(set(metrics), {"Earthquakes shown", "Largest magnitude", "Median depth (km)"})
        self.assertEqual(int(metrics["Earthquakes shown"]), len(expected))
        self.assertIn(f"Total stored earthquake records: {total}", [item.value for item in app.caption])
        if not expected:
            self.assertEqual(metrics["Largest magnitude"], "-")
            self.assertEqual(metrics["Median depth (km)"], "-")
            self.assertEqual(len(app.get("vega_lite_chart")), 0)
            return
        # Check displayed metrics against the fixture records supplied to the view.
        self.assertEqual(float(metrics["Largest magnitude"]), max(row["mag"] for row in expected))
        self.assertEqual(float(metrics["Median depth (km)"]),
                         statistics.median(row["depth_km"] for row in expected))
        (bands, _), (scatter, _) = self.chart_data(app)
        self.assertEqual(int(bands.Earthquakes.sum()), len(expected))
        self.assertEqual(list(scatter.columns), ["Depth (km)", "Magnitude"])
        self.assertEqual(list(scatter.itertuples(index=False, name=None)),
                         [(row["depth_km"], row["mag"]) for row in expected])

    def replace_records(self, rows):
        with closing(sqlite3.connect(self.path)) as conn:
            with conn:
                conn.execute("DELETE FROM records")
            for row in rows:
                add_record(conn, row)

    def assert_loading_error(self, app):
        self.assertEqual(len(app.exception), 0)
        self.assertGreater(len(app.error), 0)
        self.assertEqual(len(app.metric), 0)
        self.assertEqual(len(app.get("vega_lite_chart")), 0)
        self.assertEqual([button.label for button in app.button], ["Log out"])
        self.assertIs(app.session_state["authenticated"], True)

    @contextmanager
    def tracked_connections(self, authorizer=None):
        opened = []
        real_connect = sqlite3.connect

        def connect(*args, **kwargs):
            self.assertEqual(args[0], self.path.as_uri() + "?mode=ro")
            self.assertIs(kwargs.get("uri"), True)
            self.assertEqual(kwargs.get("timeout"), 10)
            kwargs["check_same_thread"] = False  # Inspect closure across AppTest threads.
            conn = real_connect(*args, **kwargs)
            self.addCleanup(conn.close)
            with self.assertRaises(sqlite3.OperationalError):
                conn.execute("UPDATE records SET mag = mag")
            if authorizer is not None:
                conn.set_authorizer(authorizer)
            opened.append(conn)
            return conn

        with patch("sqlite3.connect", side_effect=connect):
            yield opened
        for conn in opened:
            with self.assertRaisesRegex(sqlite3.ProgrammingError, "closed"):
                conn.execute("SELECT 1")

    def test_logged_out_page_and_direct_dashboard_block_data_access(self):
        before = self.path.read_bytes()
        with patch.object(dashboard, "get_earthquakes", wraps=get_earthquakes) as reader:
            with patch("sqlite3.connect", wraps=sqlite3.connect) as connect:
                app = AppTest.from_file(APP, default_timeout=10).run()
                self.assertEqual(len(app.radio), 0)
                self.assertEqual(len(app.metric), 0)
                direct = AppTest.from_string(
                    'from app_view.dashboard import show_dashboard\nshow_dashboard()\n'
                    'import streamlit as st\nst.text("Protected marker")\n',
                    default_timeout=10,
                ).run()
                self.assertEqual(len(direct.exception), 0)
                self.assertEqual(len(direct.text), 0)
                self.assertEqual(len(direct.subheader), 0)
                self.assertEqual(len(direct.metric), 0)
                self.assertEqual(len(direct.get("vega_lite_chart")), 0)
                connect.assert_not_called()
            reader.assert_not_called()
        self.assertTrue(self.path.read_bytes() == before)

    def test_metrics_chart_payloads_titles_and_axes_match_default_subset(self):
        app = self.dashboard()
        self.assert_dashboard(app, self.rows[1:], total=8)
        widget = app.number_input(key="dashboard_minimum_magnitude")
        self.assertEqual(widget.label, "Minimum magnitude")
        self.assertIs(type(widget.value), float)
        self.assertEqual(widget.value, 2.5)
        self.assertEqual(widget.proto.step, 0.1)
        self.assertEqual([item.value for item in app.subheader],
                         ["Dashboard", "Magnitude distribution", "Depth versus magnitude"])
        self.assertTrue(any("stored in this application" in item.value and "saved edits" in item.value
                            for item in app.markdown))
        (bands, bar_spec), (_, scatter_spec) = self.chart_data(app)
        self.assertEqual(bands.to_dict("list"), {
            "Magnitude band": ["2 <= M < 3", "3 <= M < 4", "4 <= M < 5",
                               "5 <= M < 6", "10 <= M < 11"],
            "Earthquakes": [1, 2, 2, 1, 1],
        })
        self.assertEqual(bar_spec["mark"]["type"], "bar")
        self.assertIsNone(bar_spec["encoding"]["x"]["sort"])
        self.assertEqual(bar_spec["encoding"]["x"]["title"], "Magnitude band")
        self.assertEqual(bar_spec["encoding"]["y"]["title"], "Number of earthquakes")
        self.assertEqual(scatter_spec["mark"]["type"], "circle")
        self.assertEqual(scatter_spec["encoding"]["x"]["field"], "Depth (km)")
        self.assertEqual(scatter_spec["encoding"]["y"]["field"], "Magnitude")
        self.assertEqual(scatter_spec["encoding"]["x"]["title"], "Depth (km)")
        self.assertEqual(scatter_spec["encoding"]["y"]["title"], "Magnitude")

    def test_inclusive_filter_updates_all_metrics_and_both_chart_inputs(self):
        app = self.dashboard()
        cases = [(4.0, self.rows[4:]), (4.1, self.rows[6:]),
                 (10.0, self.rows[-1:]), (-100.0, self.rows)]
        for threshold, expected in cases:
            with self.subTest(threshold=threshold):
                app.number_input(key="dashboard_minimum_magnitude").set_value(threshold).run()
                self.assert_dashboard(app, expected, total=8)

    def test_empty_dataset_displays_zero_dashes_and_no_charts(self):
        self.replace_records([])
        app = self.dashboard()
        self.assert_dashboard(app, [], total=0)
        self.assertIn("No earthquake records are available.", [item.value for item in app.info])

    def test_no_matches_remove_previous_metrics_and_chart_data(self):
        app = self.dashboard()
        app.number_input(key="dashboard_minimum_magnitude").set_value(100.0).run()
        self.assert_dashboard(app, [], total=8)
        self.assertIn("No earthquakes meet the selected threshold.", [item.value for item in app.info])
        app.number_input(key="dashboard_minimum_magnitude").set_value(4.0).run()
        self.assert_dashboard(app, self.rows[4:], total=8)

    def test_single_record_has_one_band_and_one_scatter_point(self):
        rows = [record(mag=4.2, depth_km=8.75)]
        self.replace_records(rows)
        app = self.dashboard()
        self.assert_dashboard(app, rows, total=1)
        bands = self.chart_data(app)[0][0]
        self.assertEqual(bands.to_dict("list"), {"Magnitude band": ["4 <= M < 5"], "Earthquakes": [1]})

    def test_hand_checked_even_median_and_zero_metrics(self):
        rows = [record(mag=4.2, depth_km=depth) for depth in (10.0, 2.0, 40.0, 8.0)]
        self.replace_records(rows)
        app = self.dashboard()
        self.assert_dashboard(app, rows, total=4)
        # Sorted depths 2, 8, 10, 40 have middle pair 8 and 10, giving 9.
        self.assertEqual({item.label: item.value for item in app.metric}, {
            "Earthquakes shown": "4", "Largest magnitude": "4.2", "Median depth (km)": "9.0",
        })
        zeros = [record(mag=0.0, depth_km=0.0)]
        self.replace_records(zeros)
        app.number_input(key="dashboard_minimum_magnitude").set_value(0.0).run()
        self.assert_dashboard(app, zeros, total=1)
        self.assertEqual({item.label: item.value for item in app.metric}, {
            "Earthquakes shown": "1", "Largest magnitude": "0.0", "Median depth (km)": "0.0",
        })

    def test_identical_magnitudes_and_duplicate_points_remain_separate_records(self):
        rows = [record(mag=4.2, depth_km=depth) for depth in (2.0, 9.0, 9.0)]
        self.replace_records(rows)
        app = self.dashboard()
        self.assert_dashboard(app, rows, total=3)
        bands = self.chart_data(app)[0][0]
        self.assertEqual(bands.to_dict("list"), {"Magnitude band": ["4 <= M < 5"], "Earthquakes": [3]})

    def test_saved_backend_add_edit_delete_appear_on_ordinary_dashboard_rerun(self):
        app = self.dashboard()
        added = record(time="2026-02-01 12:00:00", mag=7.5, depth_km=14.0)
        with closing(sqlite3.connect(self.path)) as conn:
            update_record(conn, self.ids[0], "mag", 4.2)
            update_record(conn, self.ids[0], "depth_km", 9.0)
            delete_record(conn, self.ids[-1])
            add_record(conn, added)
        expected = [dict(self.rows[0], mag=4.2, depth_km=9.0), *self.rows[1:-1], added]
        before = self.path.read_bytes()
        app.run()
        self.assert_dashboard(app, expected, total=8)
        self.assertTrue(self.path.read_bytes() == before)

    def test_saved_management_form_edit_appears_when_returning_to_dashboard(self):
        app = self.dashboard()
        app.radio(key="app_view").set_value("Manage records").run()
        app.selectbox(key="manage_row_id").select(self.ids[0]).run()
        app.selectbox(key="manage_field").select("mag").run()
        app.text_input(key="manage_edit_value").input("6.0")
        app.button(key="manage_edit_submit").click().run()
        self.assertEqual(len(app.exception), 0)
        before = self.path.read_bytes()
        app.radio(key="app_view").set_value("Dashboard").run()
        self.assert_dashboard(app, [dict(self.rows[0], mag=6.0), *self.rows[1:]], total=8)
        self.assertTrue(self.path.read_bytes() == before)

    def test_read_only_connections_close_and_interactions_preserve_database_bytes(self):
        app = self.login()
        before = self.path.read_bytes()
        with self.tracked_connections() as opened:
            app.radio(key="app_view").set_value("Dashboard").run()
            app.number_input(key="dashboard_minimum_magnitude").set_value(4.0).run()
            app.number_input(key="dashboard_minimum_magnitude").set_value(100.0).run()
            app.run()
        self.assertEqual(len(opened), 4)
        self.assertEqual(len(app.exception), 0)
        self.assertTrue(self.path.read_bytes() == before)
        self.assertEqual(set(self.folder.iterdir()), {self.path})

    def test_query_failure_closes_connection_without_reporting_empty_data(self):
        app = self.login()
        before = self.path.read_bytes()

        def deny_reads(action, table, column, database, source):
            return sqlite3.SQLITE_DENY if action == sqlite3.SQLITE_READ and table == "records" else sqlite3.SQLITE_OK

        with self.tracked_connections(authorizer=deny_reads) as opened:
            app.radio(key="app_view").set_value("Dashboard").run()
        self.assertEqual(len(opened), 1)
        self.assert_loading_error(app)
        self.assertIn("could not be read", app.error[0].value)
        self.assertTrue(self.path.read_bytes() == before)

    def test_missing_database_keeps_logout_without_creating_file_or_directory(self):
        app = self.login()
        missing = self.folder / "missing" / "app.db"
        with patch.dict(os.environ, {"CST1510_DB_PATH": str(missing)}):
            with patch("sqlite3.connect", wraps=sqlite3.connect) as connect:
                app.radio(key="app_view").set_value("Dashboard").run()
                connect.assert_not_called()
            self.assert_loading_error(app)
            self.assertIn("database is missing", app.error[0].value)
            self.assertFalse(missing.exists())
            self.assertFalse(missing.parent.exists())
            app.button(key="logout").click().run()
            self.assertIs(app.session_state["authenticated"], False)

    def test_connection_failure_has_safe_message_and_keeps_logout(self):
        app = self.login()
        before = self.path.read_bytes()
        with patch("sqlite3.connect", side_effect=sqlite3.OperationalError("private diagnostic")):
            app.radio(key="app_view").set_value("Dashboard").run()
        self.assert_loading_error(app)
        self.assertIn("could not be read", app.error[0].value)
        self.assertNotIn("private diagnostic", app.error[0].value)
        self.assertTrue(self.path.read_bytes() == before)

    def test_corrupt_missing_table_and_invalid_schema_are_errors_not_empty_results(self):
        corrupt = self.folder / "corrupt.db"
        corrupt.write_bytes(b"Not a SQLite database.")
        empty = self.folder / "empty.db"
        empty.touch()
        invalid = self.folder / "invalid.db"
        with closing(sqlite3.connect(invalid)) as conn:
            conn.execute("CREATE TABLE records (place TEXT)")
        for path, message in ((corrupt, "could not be read"), (empty, "records table is missing"),
                              (invalid, "records are invalid")):
            with self.subTest(database=path.name):
                app = self.login()
                before = path.read_bytes()
                with patch.dict(os.environ, {"CST1510_DB_PATH": str(path)}):
                    app.radio(key="app_view").set_value("Dashboard").run()
                    self.assert_loading_error(app)
                    self.assertIn(message, app.error[0].value)
                self.assertTrue(path.read_bytes() == before)

    def test_invalid_record_below_threshold_is_not_silently_discarded(self):
        app = self.login()
        with closing(sqlite3.connect(self.path)) as conn:
            with conn:
                conn.execute("UPDATE records SET significance = ? WHERE rowid = ?", (1.5, self.ids[0]))
        before = self.path.read_bytes()
        with self.tracked_connections() as opened:
            app.radio(key="app_view").set_value("Dashboard").run()
        self.assertEqual(len(opened), 1)
        self.assert_loading_error(app)
        self.assertIn("records are invalid", app.error[0].value)
        self.assertTrue(self.path.read_bytes() == before)

    def test_logout_removes_dashboard_and_blocks_further_queries(self):
        app = self.dashboard()
        with patch.object(dashboard, "get_earthquakes", wraps=get_earthquakes) as reader:
            app.button(key="logout").click().run()
            app.run()
            reader.assert_not_called()
        self.assertEqual(len(app.exception), 0)
        self.assertIs(app.session_state["authenticated"], False)
        self.assertEqual(len(app.metric), 0)
        self.assertEqual(len(app.get("vega_lite_chart")), 0)
        self.assertEqual(len(app.number_input), 0)
        self.assertEqual(len(app.radio), 0)
