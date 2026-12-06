"""Regressions for the crashes recorded in CW2_AUDIT.md."""

import contextlib
import io
import secrets
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import pandas as pd
import requests

import auth
import fetch_data


class ApiRegressionChecks(unittest.TestCase):
    def feature(self, **changes):
        item = {
            "properties": {"mag": 3.0, "place": "Synthetic Bay", "time": 0,
                           "magType": "ml", "sig": 5, "tsunami": 0},
            "geometry": {"coordinates": [0, 0, 12]},
        }
        item.update(changes)
        return item

    def test_empty_or_malformed_envelopes_return_empty_seven_column_table(self):
        for payload in (None, {}, [], {"features": None}, {"features": {}},
                        {"features": []}, {"features": [None, "bad", 4]}):
            with self.subTest(kind=type(payload).__name__):
                result = fetch_data.tidy_data(fetch_data.make_table(payload, "features"))
                self.assertTrue(result.empty)
                self.assertEqual(list(result.columns), fetch_data.KEEP)

    def test_malformed_rows_are_dropped_without_losing_valid_rows(self):
        rows = [self.feature(), self.feature(geometry=None),
                self.feature(geometry={"coordinates": [0, 1]}),
                self.feature(properties={"mag": "invalid"}),
                self.feature(geometry={"coordinates": [0, 0, float("inf")]})]
        result = fetch_data.tidy_data(fetch_data.make_table({"features": rows}, "features"))
        self.assertEqual(len(result), 1)
        self.assertEqual(result.iloc[0]["depth_km"], 12)
        self.assertEqual(result.iloc[0]["time"], "1970-01-01 00:00:00")

    def test_request_and_json_failures_are_handled(self):
        response = Mock()
        response.raise_for_status.return_value = None
        response.json.side_effect = ValueError()
        with patch.object(requests, "get", return_value=response), contextlib.redirect_stdout(io.StringIO()):
            self.assertIsNone(fetch_data.get_data("https://example.invalid", {}))
        with patch.object(requests, "get", side_effect=requests.Timeout()), contextlib.redirect_stdout(io.StringIO()):
            self.assertIsNone(fetch_data.get_data("https://example.invalid", {}))

    def test_bad_refresh_does_not_overwrite_existing_csv(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "raw.csv"
            original = b"saved,data\n1,2\n"
            path.write_bytes(original)
            with patch.object(fetch_data, "RAW_FILE", path), patch.object(
                fetch_data, "get_data", return_value={"features": []}
            ), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(fetch_data.main(), 1)
            self.assertTrue(path.read_bytes() == original)
            with self.assertRaises(ValueError):
                fetch_data.save_data(pd.DataFrame(columns=fetch_data.KEEP), path)
            self.assertTrue(path.read_bytes() == original)


class LegacyAccountRegressionChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.password = secrets.token_urlsafe(18)
        cls.hashed = auth.generate_hash(cls.password)

    def test_malformed_lines_and_credentials_do_not_crash_login_or_duplicate_check(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "users.txt"
            path.write_text("\nmissing-separator\nbroken,invalid\n"
                            + "Valid," + self.hashed + "\n", encoding="utf-8")
            before = path.read_bytes()
            self.assertTrue(auth.user_exists("valid", path))
            self.assertTrue(auth.login_user("VALID", self.password, path)[0])
            self.assertFalse(auth.login_user("broken", self.password, path)[0])
            self.assertFalse(auth.register_user("valid", self.password, path)[0])
            self.assertTrue(path.read_bytes() == before)

    def test_invalid_stored_values_and_oversized_unicode_password_fail_closed(self):
        for hashed in ("", "bad", None):
            self.assertFalse(auth.is_valid_hash(self.password, hashed))
        self.assertFalse(auth.is_valid_hash("\u00e9" * 37, self.hashed))

    def test_registration_after_missing_final_newline_preserves_old_account(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "users.txt"
            path.write_text("Existing," + self.hashed, encoding="utf-8")
            self.assertTrue(auth.register_user("New", self.password, path)[0])
            self.assertTrue(auth.login_user("Existing", self.password, path)[0])
            self.assertTrue(auth.login_user("New", self.password, path)[0])
