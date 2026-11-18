"""Lab acceptance checks; user records are written only to temporary folders."""
import tempfile
import unittest
from pathlib import Path

import pandas as pd

import auth
import fetch_data


class ProjectChecks(unittest.TestCase):
    def test_registration_and_login(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "DATA" / "users.txt"
            self.assertFalse(auth.login_user("nobody", "whatever1", path)[0])
            for name, password in [("anna", "short"), ("", "longenough1"),
                                   ("a,b", "longenough1"), ("a\nb", "longenough1"),
                                   ("anna", "x" * 73)]:
                self.assertFalse(auth.register_user(name, password, path)[0])
            self.assertTrue(auth.register_user("anna", "longenough1", path)[0])
            self.assertFalse(auth.register_user("Anna", "longenough1", path)[0])
            self.assertTrue(auth.login_user(" ANNA ", "longenough1", path)[0])
            wrong = auth.login_user("anna", "wrong-password", path)
            self.assertFalse(wrong[0])
            self.assertEqual(wrong, auth.login_user("nobody", "wrong-password", path))
            self.assertFalse(auth.login_user("anna", "x" * 73, path)[0])
            self.assertNotIn("longenough1", path.read_text())

    def test_hashes_have_random_salts(self):
        first = auth.generate_hash("Magic1234")
        self.assertNotEqual(first, auth.generate_hash("Magic1234"))
        self.assertTrue(auth.is_valid_hash("Magic1234", first))
        self.assertFalse(auth.is_valid_hash("Wrong1234", first))

    def test_saved_data_meets_lab_requirements(self):
        df = pd.read_csv(fetch_data.RAW_FILE)
        self.assertGreaterEqual(len(df), 50)
        self.assertLessEqual(len(df.columns), 12)
        self.assertGreaterEqual(len(df.select_dtypes("number").columns), 1)
        self.assertGreaterEqual(len(df.select_dtypes(exclude="number").columns), 1)
        self.assertTrue(all(c.islower() and " " not in c and "." not in c for c in df.columns))
        self.assertFalse(df[fetch_data.MUST_HAVE].isna().any().any())


if __name__ == "__main__":
    unittest.main()
