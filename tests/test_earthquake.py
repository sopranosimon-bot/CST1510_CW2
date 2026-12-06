"""Focused class/adapter checks; only disposable database fixtures are written."""

import csv
import math
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from app_model.records import COLUMNS, add_record, get_all_records, get_earthquakes
from app_model.schema import create_record_table
from earthquake import Earthquake
from tests.helpers import record


class EarthquakeChecks(unittest.TestCase):
    def setUp(self):
        self.values = {
            "time": "2026-01-01 12:00:00",
            "place": "Practice location",
            "mag": 4.2,
            "mag_type": "mw",
            "depth_km": 10.0,
            "significance": 100,
            "tsunami": 0,
        }
        self.quake = Earthquake(**self.values)

    def test_constructor_preserves_all_seven_named_values(self):
        # Check constructor storage separately from dictionary export.
        self.assertEqual(vars(self.quake), self.values)

    def test_to_dict_has_exact_fields_values_and_round_trips(self):
        self.quake.row_id = 99
        exported = self.quake.to_dict()
        self.assertEqual(exported, self.values)
        self.assertEqual(list(exported), list(self.values))
        self.assertEqual(vars(Earthquake(**exported)), self.values)

    def test_to_dict_returns_independent_dictionaries(self):
        first = self.quake.to_dict()
        second = self.quake.to_dict()
        self.assertIsNot(first, second)
        first["mag"] = 9.0
        del first["time"]
        first["row_id"] = 99
        self.assertEqual(vars(self.quake), self.values)
        self.assertEqual(second, self.values)
        self.assertEqual(self.quake.to_dict(), self.values)

    def test_summary_returns_the_established_text(self):
        self.assertEqual(
            self.quake.summary(), "Magnitude 4.2 earthquake at Practice location"
        )

    def test_magnitude_boundary_is_inclusive_without_rounding(self):
        cases = [
            (4.0, True),
            (4.2, True),
            (5.0, False),
            (math.nextafter(4.2, -math.inf), True),
            (math.nextafter(4.2, math.inf), False),
        ]
        for minimum, expected in cases:
            with self.subTest(minimum=minimum):
                self.assertIs(self.quake.meets_magnitude(minimum), expected)

    def test_real_csv_row_uses_numeric_measurements_and_integer_flags(self):
        path = Path(__file__).resolve().parents[1] / "DATA" / "raw.csv"
        with path.open(encoding="utf-8-sig", newline="") as source:
            reader = csv.DictReader(source)
            self.assertEqual(reader.fieldnames, list(self.values))
            raw = next(reader)

        # DictReader returns text; convert at the caller, not in the constructor.
        values = {
            "time": raw["time"],
            "place": raw["place"],
            "mag": float(raw["mag"]),
            "mag_type": raw["mag_type"],
            "depth_km": float(raw["depth_km"]),
            "significance": int(raw["significance"]),
            "tsunami": int(raw["tsunami"]),
        }
        quake = Earthquake(**values)
        self.assertEqual(vars(quake), values)
        self.assertIsInstance(quake.mag, float)
        self.assertIsInstance(quake.depth_km, float)
        self.assertIs(type(quake.significance), int)
        self.assertIs(type(quake.tsunami), int)
        self.assertEqual(quake.summary(), f"Magnitude {values['mag']} earthquake at {values['place']}")
        self.assertIs(quake.meets_magnitude(values["mag"]), True)
        self.assertIs(quake.meets_magnitude(math.nextafter(values["mag"], math.inf)), False)


class EarthquakeAdapterChecks(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / "records.db"
        self.conn = sqlite3.connect(self.path)
        self.addCleanup(self.conn.close)

    def _create_legacy_table(self):
        # Model a database that predates the current schema/validation rules.
        self.conn.execute("""CREATE TABLE records (
            time TEXT, place TEXT, mag, mag_type TEXT,
            depth_km, significance, tsunami
        )""")

    def _insert_unvalidated(self, values):
        self.conn.execute("""INSERT INTO records
            (time, place, mag, mag_type, depth_km, significance, tsunami)
            VALUES (?, ?, ?, ?, ?, ?, ?)""",
            tuple(values[column] for column in COLUMNS))

    def test_database_rows_become_typed_objects_in_reader_order(self):
        fixtures = [
            record(mag=4.2, depth_km=10.5, significance=100, tsunami=1),
            record(place="Beta Ridge", mag=0.0, depth_km=0.0, significance=0),
        ]
        for values in fixtures:
            add_record(self.conn, values)
        with patch("app_model.records.get_all_records", wraps=get_all_records) as reader:
            earthquakes = get_earthquakes(self.conn)
        reader.assert_called_once_with(self.conn)
        self.assertIsInstance(earthquakes, list)
        self.assertEqual(len(earthquakes), len(fixtures))
        for quake, expected in zip(earthquakes, fixtures):
            self.assertIsInstance(quake, Earthquake)
            self.assertEqual(vars(quake), expected)
            self.assertEqual(quake.to_dict(), expected)
            self.assertFalse(hasattr(quake, "row_id"))
            self.assertIs(type(quake.mag), float)
            self.assertIs(type(quake.depth_km), float)
            self.assertIs(type(quake.significance), int)
            self.assertIs(type(quake.tsunami), int)
            self.assertTrue(quake.meets_magnitude(expected["mag"]))

    def test_empty_table_returns_empty_list(self):
        create_record_table(self.conn)
        before = get_all_records(self.conn)
        self.assertTrue(before.empty)
        self.assertEqual(get_earthquakes(self.conn), [])
        pd.testing.assert_frame_equal(get_all_records(self.conn), before)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM records").fetchone()[0], 0)

    def test_missing_table_keeps_existing_reader_behavior(self):
        before = get_all_records(self.conn)
        self.assertTrue(before.empty)
        self.assertEqual(list(before.columns), ["row_id", *COLUMNS])
        self.assertEqual(get_earthquakes(self.conn), [])
        pd.testing.assert_frame_equal(get_all_records(self.conn), before)
        self.assertIsNone(self.conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'records'"
        ).fetchone())

    def test_read_only_connection_dataframe_and_database_are_preserved(self):
        values = record(mag=4.2)
        add_record(self.conn, values)
        before_bytes = self.path.read_bytes()
        before_frame = get_all_records(self.conn)
        read_only = sqlite3.connect(self.path.resolve().as_uri() + "?mode=ro", uri=True)
        self.addCleanup(read_only.close)
        earthquakes = get_earthquakes(read_only)
        self.assertEqual([quake.to_dict() for quake in earthquakes], [values])
        self.assertIsInstance(before_frame, pd.DataFrame)
        self.assertEqual(list(before_frame.columns), ["row_id", *COLUMNS])
        pd.testing.assert_frame_equal(get_all_records(read_only), before_frame)
        self.assertEqual(read_only.total_changes, 0)
        self.assertEqual(self.path.read_bytes(), before_bytes)

    def test_caller_keeps_ownership_of_pending_transaction(self):
        row_id = add_record(self.conn, record())
        self.conn.execute("UPDATE records SET mag = ? WHERE rowid = ?", (4.2, row_id))
        self.assertTrue(self.conn.in_transaction)
        changes_before = self.conn.total_changes
        self.assertEqual(get_earthquakes(self.conn)[0].mag, 4.2)
        self.assertTrue(self.conn.in_transaction)
        self.assertEqual(self.conn.total_changes, changes_before)
        self.conn.rollback()
        self.assertEqual(get_all_records(self.conn).iloc[0]["mag"], 2.0)

    def test_valid_numeric_text_uses_existing_validation(self):
        self._create_legacy_table()
        with self.conn:
            self._insert_unvalidated(record(
                mag="4.2", depth_km="10.5", significance="100.0", tsunami="1.0"
            ))
        quake = get_earthquakes(self.conn)[0]
        self.assertEqual(quake.to_dict(), record(
            mag=4.2, depth_km=10.5, significance=100, tsunami=1
        ))
        self.assertIs(type(quake.mag), float)
        self.assertIs(type(quake.depth_km), float)
        self.assertIs(type(quake.significance), int)
        self.assertIs(type(quake.tsunami), int)

    def test_invalid_numeric_values_raise_without_changing_saved_data(self):
        self._create_legacy_table()
        cases = [(column, None) for column in ("mag", "depth_km", "significance", "tsunami")]
        cases += [
            ("mag", "nan"), ("depth_km", float("inf")),
            ("significance", 10.5), ("tsunami", 0.5),
            ("significance", -1), ("tsunami", 2),
        ]
        for column, value in cases:
            with self.subTest(column=column, value=value):
                with self.conn:
                    self.conn.execute("DELETE FROM records")
                    self._insert_unvalidated(record(**{column: value}))
                before = get_all_records(self.conn)
                with self.assertRaisesRegex(ValueError, column):
                    get_earthquakes(self.conn)
                pd.testing.assert_frame_equal(get_all_records(self.conn), before)
