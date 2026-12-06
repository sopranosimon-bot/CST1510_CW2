"""Historical study download/install checks: synthetic network and temporary data only."""

import copy
from contextlib import closing, redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import secrets
import sqlite3
import tempfile
import unittest
from unittest.mock import Mock, patch

import requests

import fetch_data
import load_data
from app_model.records import COLUMNS, add_record, load_csv, validate_record
from app_model.schema import create_user_table
from app_model.users import add_user, generate_hash
from tests.helpers import record, write_csv


def event(event_id="synthetic-a", milliseconds=None, **properties):
    props = dict(type="earthquake", time=fetch_data.START_MS if milliseconds is None else milliseconds,
                 place="Synthetic study location", mag=4.0, magType="mb", sig=10, tsunami=0)
    props.update(properties)
    return {"type": "Feature", "id": event_id, "properties": props,
            "geometry": {"type": "Point", "coordinates": [37.0, 38.0, 12.5]}}


class SyntheticApi:
    def __init__(self, events, after_count=None):
        self.events = events
        self.after_count = len(events) if after_count is None else after_count
        self.count_calls = 0
        self.calls = []

    def __call__(self, url, params, timeout):
        self.calls.append((url, params.copy(), timeout))
        if url == fetch_data.COUNT_URL:
            self.count_calls += 1
            payload = {"count": len(self.events) if self.count_calls == 1 else self.after_count,
                       "maxAllowed": 20000}
        else:
            start = params["offset"] - 1
            features = self.events[start:start + params["limit"]]
            payload = {"type": "FeatureCollection", "metadata": {"count": len(features)},
                       "features": features}
        response = Mock()
        response.raise_for_status.return_value = None
        response.json.return_value = copy.deepcopy(payload)
        return response


class StudyDownloadChecks(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        write_csv(self.folder / "raw.csv")
        (self.folder / "dataset_manifest.json").write_text('{"previous": true}\n', encoding="utf-8")
        self.original = {p.name: p.read_bytes() for p in self.folder.iterdir()}

    def assert_live_unchanged(self):
        for name, content in self.original.items():
            self.assertEqual((self.folder / name).read_bytes(), content)

    def stage(self, events, **kwargs):
        api = SyntheticApi(events)
        with patch.object(fetch_data.requests, "get", side_effect=api):
            candidate = fetch_data.stage_study(self.folder, **kwargs)
        return candidate, api

    def test_exact_query_and_complete_pagination_without_a_total_cap(self):
        expected = dict(format="geojson", eventtype="earthquake", starttime="2023-02-01T00:00:00Z",
                        endtime="2023-03-01T00:00:00Z", minlatitude=35, maxlatitude=40,
                        minlongitude=34, maxlongitude=41, minmagnitude=4.0, orderby="time-asc")
        self.assertEqual(fetch_data.PARAMS, expected)
        events = [event(f"synthetic-{i}", fetch_data.START_MS + i) for i in range(5)]
        candidate, api = self.stage(events, page_size=2)
        queries = [p for url, p, _ in api.calls if url == fetch_data.URL]
        self.assertEqual([p["offset"] for p in queries], [1, 3, 5])
        self.assertEqual([p["limit"] for p in queries], [2, 2, 1])
        self.assertEqual([p for url, p, _ in api.calls if url == fetch_data.COUNT_URL], [expected, expected])
        table, manifest = fetch_data.read_study_candidate(candidate)
        self.assertEqual(len(table), 5)
        self.assertEqual(manifest["page_queries"], queries)
        self.assertEqual(manifest["counts"], dict(api_before=5, api_after=5, fetched=5, unique=5,
                                                 exported=5, boundary_excluded=0))
        self.assert_live_unchanged()

    def test_service_page_size_limit_is_enforced(self):
        for size in (0, 20001, True, 1.5):
            with self.subTest(size=size), patch.object(fetch_data.requests, "get") as network:
                with self.assertRaises(ValueError):
                    fetch_data.download_study(size)
                network.assert_not_called()

    def test_usgs_pagination_metadata_without_count_uses_independent_count_endpoint(self):
        api = SyntheticApi([event()])
        def network(url, params, timeout):
            response = api(url, params, timeout)
            if url == fetch_data.URL:
                payload = response.json.return_value
                payload["metadata"] = {"status": 200, "limit": params["limit"], "offset": params["offset"]}
            return response
        with patch.object(fetch_data.requests, "get", side_effect=network):
            candidate = fetch_data.stage_study(self.folder)
        table, manifest = fetch_data.read_study_candidate(candidate)
        self.assertEqual(len(table), 1)
        self.assertEqual(manifest["counts"]["api_before"], 1)
        self.assertEqual(manifest["counts"]["api_after"], 1)

    def test_inclusive_start_and_magnitude_but_exclusive_end_are_reconciled(self):
        first = event("start")
        first["geometry"]["coordinates"] = [34, 35, 0]
        last = event("last", fetch_data.END_MS - 1, mag=7.8)
        last["geometry"]["coordinates"] = [41, 40, 20]
        candidate, _ = self.stage([first, last, event("excluded", fetch_data.END_MS)])
        table, manifest = fetch_data.read_study_candidate(candidate)
        self.assertEqual(list(table["time"]), ["2023-02-01 00:00:00", "2023-02-28 23:59:59"])
        self.assertEqual(list(table["mag"]), [4.0, 7.8])
        self.assertEqual(manifest["source_event_ids"], ["start", "last", "excluded"])
        self.assertEqual(manifest["exported_event_ids"], ["start", "last"])
        self.assertEqual(manifest["counts"]["boundary_excluded"], 1)
        self.assertEqual(manifest["counts"]["api_before"], len(table) + 1)
        self.assertEqual(manifest["boundary_exclusions"][0]["time_utc"], "2023-03-01T00:00:00Z")
        self.assertEqual(manifest["source_events"][1]["properties"]["time"], fetch_data.END_MS - 1)

    def test_invalid_source_records_abort_instead_of_silently_dropping_rows(self):
        invalid = [None, {}, event(""), event("old", fetch_data.START_MS - 1),
                   event("late", fetch_data.END_MS + 1), event(type="quarry blast"),
                   event(time="2023-02-01"), event(time=True), event(mag=3.9999),
                   event(mag=None), event(mag="4.0"), event(mag=float("nan")),
                   event(place=""), event(magType=None), event(sig=1.5), event(tsunami=2)]
        for coordinates in ([33.99, 38, 1], [37, 40.01, 1], [37, 38], [True, 38, 1],
                            [37, 38, float("inf")], [37, 38, 10 ** 1000]):
            item = event()
            item["geometry"]["coordinates"] = coordinates
            invalid.append(item)
        for item in invalid:
            with self.subTest(case=invalid.index(item)), patch.object(
                fetch_data.requests, "get", side_effect=SyntheticApi([item])
            ):
                with self.assertRaises(ValueError):
                    fetch_data.stage_study(self.folder)
                self.assert_live_unchanged()
                self.assertFalse((self.folder / "candidates").exists())

    def test_duplicate_ids_fail_but_distinct_events_with_equal_values_survive(self):
        with patch.object(fetch_data.requests, "get", side_effect=SyntheticApi([event(), event()])):
            with self.assertRaisesRegex(ValueError, "Duplicate source"):
                fetch_data.stage_study(self.folder)
        candidate, _ = self.stage([event("one"), event("two")])
        table, manifest = fetch_data.read_study_candidate(candidate)
        self.assertEqual(len(table), 2)
        self.assertTrue(table.iloc[0].equals(table.iloc[1]))
        self.assertEqual(manifest["exported_event_ids"], ["one", "two"])
        self.assert_live_unchanged()

    def test_changed_count_aborts_complete_looking_download(self):
        with patch.object(fetch_data.requests, "get", side_effect=SyntheticApi([event()], after_count=2)):
            with self.assertRaisesRegex(ValueError, "disagree"):
                fetch_data.stage_study(self.folder)
        self.assert_live_unchanged()
        self.assertFalse((self.folder / "candidates").exists())

    def test_incomplete_pages_and_malformed_responses_leave_existing_files(self):
        bad_pages = [None, [], {}, {"type": "FeatureCollection", "features": []},
                     {"type": "FeatureCollection", "features": [event()], "metadata": {"count": 2}},
                     {"type": "FeatureCollection", "features": [event()], "metadata": {"count": True}}]
        for payload in bad_pages:
            with self.subTest(payload_type=type(payload).__name__), patch.object(
                fetch_data, "get_data", side_effect=[{"count": 1}, payload]
            ):
                with self.assertRaises(ValueError):
                    fetch_data.stage_study(self.folder)
                self.assert_live_unchanged()

    def test_later_page_network_failure_keeps_existing_files(self):
        api = SyntheticApi([event("one"), event("two")])
        def network(url, params, timeout):
            if params.get("offset") == 2:
                raise requests.Timeout()
            return api(url, params, timeout)
        with patch.object(fetch_data.requests, "get", side_effect=network), redirect_stdout(io.StringIO()):
            with self.assertRaises(ValueError):
                fetch_data.stage_study(self.folder, page_size=1)
        self.assert_live_unchanged()
        self.assertFalse((self.folder / "candidates").exists())

    def test_invalid_json_http_errors_and_failed_final_count_are_not_published(self):
        for kind in ("json", "http", "final-count"):
            api = SyntheticApi([event()])
            def network(url, params, timeout):
                response = api(url, params, timeout)
                if kind == "json" and url == fetch_data.URL:
                    response.json.side_effect = ValueError()
                elif kind == "http" and url == fetch_data.URL:
                    response.raise_for_status.side_effect = requests.HTTPError()
                elif kind == "final-count" and api.count_calls == 2:
                    raise requests.ConnectionError()
                return response
            with self.subTest(kind=kind), patch.object(fetch_data.requests, "get", side_effect=network), redirect_stdout(io.StringIO()):
                with self.assertRaises(ValueError):
                    fetch_data.stage_study(self.folder)
                self.assert_live_unchanged()

    def test_empty_counts_and_boundary_only_results_cannot_replace_data(self):
        for events in ([], [event("boundary", fetch_data.END_MS)]):
            with patch.object(fetch_data.requests, "get", side_effect=SyntheticApi(events)):
                with self.assertRaises(ValueError):
                    fetch_data.stage_study(self.folder)
        self.assert_live_unchanged()

    def test_out_of_order_pages_are_rejected(self):
        with patch.object(fetch_data.requests, "get", side_effect=SyntheticApi([
            event("later", fetch_data.START_MS + 1), event("earlier")
        ])):
            with self.assertRaisesRegex(ValueError, "ascending"):
                fetch_data.stage_study(self.folder)

    def test_candidate_checksum_columns_numeric_types_and_provenance(self):
        candidate, _ = self.stage([event()])
        table, manifest = fetch_data.read_study_candidate(candidate)
        self.assertEqual(list(table.columns), COLUMNS)
        values = table.to_dict("records")[0]
        self.assertIs(type(values["mag"]), float)
        self.assertIs(type(values["depth_km"]), float)
        self.assertIs(type(values["significance"]), int)
        self.assertIs(type(values["tsunami"]), int)
        self.assertTrue(manifest["retrieved_at_utc"].endswith("Z"))
        self.assertEqual(manifest["csv_sha256"], hashlib.sha256((candidate / "raw.csv").read_bytes()).hexdigest())
        with (candidate / "raw.csv").open("ab") as stream:
            stream.write(b"tampered")
        with self.assertRaisesRegex(ValueError, "checksum"):
            fetch_data.read_study_candidate(candidate)

    def test_manifest_source_or_count_tampering_is_rejected(self):
        candidate, _ = self.stage([event()])
        path = candidate / "dataset_manifest.json"
        original = json.loads(path.read_text(encoding="utf-8"))
        for field in ("counts", "source_event_ids", "source_events", "query", "page_queries", "retrieved_at_utc"):
            changed = copy.deepcopy(original)
            changed[field] = [] if field.startswith("source") else {}
            path.write_text(json.dumps(changed), encoding="utf-8")
            with self.subTest(field=field), self.assertRaises(ValueError):
                fetch_data.read_study_candidate(candidate)

    def test_general_crud_validation_remains_separate_from_study_boundaries(self):
        values = validate_record(record(mag=2.0, time="2026-01-01 10:00:00"))
        self.assertEqual(values["mag"], 2.0)
        self.assertEqual(values["time"], "2026-01-01 10:00:00")


class StudyInstallationChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.hashed = generate_hash(secrets.token_urlsafe(18))

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        self.db = self.folder / "app.db"
        write_csv(self.folder / "raw.csv")
        (self.folder / "users.txt").write_text("Synthetic," + self.hashed + "\n", encoding="utf-8")
        (self.folder / "dataset_manifest.json").write_text('{"previous": true}\n', encoding="utf-8")
        with closing(sqlite3.connect(self.db)) as conn:
            create_user_table(conn)
            add_user(conn, "Synthetic", self.hashed)
            add_user(conn, "Another", self.hashed, "admin")
            load_csv(conn, self.folder / "raw.csv")
            conn.execute("DELETE FROM records WHERE rowid = 2")
            conn.execute("CREATE TABLE notes (note TEXT)")
            conn.execute("INSERT INTO notes VALUES ('Retain unrelated table')")
            conn.commit()
        with patch.object(fetch_data.requests, "get", side_effect=SyntheticApi([
            event("one"), event("two", fetch_data.START_MS + 1000, mag=5.2)
        ])):
            self.candidate = fetch_data.stage_study(self.folder)
        self.original_files = {n: (self.folder / n).read_bytes()
                               for n in (*load_data.STUDY_FILES, "users.txt")}

    def snapshot(self, path=None, protected=False):
        with closing(sqlite3.connect((path or self.db).as_uri() + "?mode=ro", uri=True)) as conn:
            return load_data.database_snapshot(conn, exclude_records=protected)

    def install(self):
        return load_data.install_study(self.candidate, self.folder, self.db, streamlit_stopped=True)

    def assert_original_files(self):
        for name, content in self.original_files.items():
            self.assertTrue((self.folder / name).read_bytes() == content, f"Changed file: {name}")

    def test_success_preserves_accounts_schema_other_tables_and_verified_backup(self):
        before, protected = self.snapshot(), self.snapshot(protected=True)
        with patch.object(load_data, "migrate_users_file", side_effect=AssertionError("No migration")), patch.object(
            load_data, "load_csv", side_effect=AssertionError("No internally committing loader")
        ):
            result = self.install()
        self.assertEqual(result["records"], 2)
        self.assertEqual(result["users"], 2)
        self.assertTrue(self.snapshot(protected=True) == protected)
        self.assertTrue(self.snapshot(result["backup"] / "app.db") == before)
        for name, content in self.original_files.items():
            self.assertTrue((result["backup"] / name).read_bytes() == content)
        self.assertTrue((self.folder / "users.txt").read_bytes() == self.original_files["users.txt"])
        self.assertEqual((self.folder / "raw.csv").read_bytes(), (self.candidate / "raw.csv").read_bytes())
        with closing(sqlite3.connect(self.db.as_uri() + "?mode=ro", uri=True)) as conn:
            self.assertEqual(conn.execute("SELECT mag FROM records ORDER BY rowid").fetchall(), [(4.0,), (5.2,)])
        self.assertFalse((self.folder / load_data.STUDY_JOURNAL).exists())

    def test_repeated_explicit_install_does_not_duplicate_accounts_or_records(self):
        protected = self.snapshot(protected=True)
        self.install()
        second = self.install()
        self.assertEqual(second["records"], 2)
        self.assertEqual(second["users"], 2)
        self.assertTrue(self.snapshot(protected=True) == protected)

    def test_configured_database_path_is_used_without_an_explicit_override(self):
        with patch.dict(os.environ, {"CST1510_DB_PATH": str(self.db)}):
            result = load_data.install_study(self.candidate, self.folder, streamlit_stopped=True)
        self.assertEqual(result["records"], 2)
        self.assertEqual(result["users"], 2)

    def test_requires_stopped_application_and_existing_database(self):
        before = self.snapshot()
        with self.assertRaisesRegex(ValueError, "Stop Streamlit"):
            load_data.install_study(self.candidate, self.folder, self.db)
        missing = self.folder / "missing.db"
        with self.assertRaisesRegex(ValueError, "existing application"):
            load_data.install_study(self.candidate, self.folder, missing, True)
        self.assertFalse(missing.exists())
        self.assertFalse((self.folder / "backups").exists())
        self.assertTrue(self.snapshot() == before)

    def test_invalid_candidate_is_rejected_before_backup_or_writes(self):
        before = self.snapshot()
        (self.candidate / "raw.csv").write_text("invalid", encoding="utf-8")
        with patch.object(load_data, "backup_local_data") as backup:
            with self.assertRaises(ValueError):
                self.install()
            backup.assert_not_called()
        self.assertTrue(self.snapshot() == before)
        self.assert_original_files()

    def test_backup_failure_prevents_replacement(self):
        before = self.snapshot()
        with patch.object(load_data, "backup_local_data", side_effect=OSError("Synthetic backup failure")):
            with self.assertRaises(OSError):
                self.install()
        self.assertTrue(self.snapshot() == before)
        self.assert_original_files()

    def test_incomplete_sqlite_backup_is_detected_before_replacement(self):
        before = self.snapshot()
        real_connect = sqlite3.connect
        class BrokenBackup(sqlite3.Connection):
            def backup(self, target, **kwargs):
                return None
        def connect(path, *args, **kwargs):
            if str(path) == self.db.as_uri() + "?mode=ro":
                kwargs["factory"] = BrokenBackup
            return real_connect(path, *args, **kwargs)
        with patch.object(load_data.sqlite3, "connect", side_effect=connect):
            with self.assertRaisesRegex(ValueError, "backup verification"):
                self.install()
        self.assertTrue(self.snapshot() == before)
        self.assert_original_files()

    def test_insert_failure_rolls_back_delete_and_partial_insert(self):
        with closing(sqlite3.connect(self.db)) as conn:
            conn.execute("""CREATE TRIGGER reject_new BEFORE INSERT ON records WHEN NEW.mag > 5
                            BEGIN SELECT RAISE(ABORT, 'synthetic rejection'); END""")
            conn.commit()
        before = self.snapshot()
        with self.assertRaises(sqlite3.IntegrityError):
            self.install()
        self.assertTrue(self.snapshot() == before)
        self.assert_original_files()

    def test_trigger_mutation_of_accounts_is_detected_and_rolled_back(self):
        with closing(sqlite3.connect(self.db)) as conn:
            conn.execute("""CREATE TRIGGER unsafe_trigger AFTER INSERT ON records
                            BEGIN UPDATE users SET role = 'changed'; END""")
            conn.commit()
        before = self.snapshot()
        with self.assertRaisesRegex(ValueError, "non-record"):
            self.install()
        self.assertTrue(self.snapshot() == before)
        self.assert_original_files()

    def test_file_publication_failure_restores_already_published_csv_and_database(self):
        before = self.snapshot()
        real_write = load_data._atomic_write
        failed = False
        def publish(path, data):
            nonlocal failed
            if path == self.folder / "dataset_manifest.json" and not failed:
                failed = True
                self.assertEqual((self.folder / "raw.csv").read_bytes(), (self.candidate / "raw.csv").read_bytes())
                raise OSError("Synthetic publication failure")
            return real_write(path, data)
        with patch.object(load_data, "_atomic_write", side_effect=publish):
            with self.assertRaises(OSError):
                self.install()
        self.assertTrue(self.snapshot() == before)
        self.assert_original_files()
        self.assertFalse((self.folder / load_data.STUDY_JOURNAL).exists())

    def test_commit_failure_restores_files_and_closes_connections(self):
        before = self.snapshot()
        real_connect = sqlite3.connect
        connections = []
        class FailedCommit(sqlite3.Connection):
            def commit(self):
                raise sqlite3.OperationalError("Synthetic commit failure")
        def connect(path, *args, **kwargs):
            if str(path) == self.db.as_uri() + "?mode=rw":
                kwargs["factory"] = FailedCommit
            conn = real_connect(path, *args, **kwargs)
            connections.append(conn)
            return conn
        with patch.object(load_data.sqlite3, "connect", side_effect=connect):
            with self.assertRaises(sqlite3.OperationalError):
                self.install()
        for conn in connections:
            with self.assertRaises(sqlite3.ProgrammingError):
                conn.execute("SELECT 1")
        self.assertTrue(self.snapshot() == before)
        self.assert_original_files()

    def test_recovery_removes_manifest_if_none_existed_before_installation(self):
        (self.folder / "dataset_manifest.json").unlink()
        before = self.snapshot()
        real_write = load_data._atomic_write
        failed = False
        def publish(path, data):
            nonlocal failed
            if path.name == "dataset_manifest.json" and not failed:
                failed = True
                real_write(path, data)
                raise OSError("Synthetic interruption after publishing a new manifest")
            return real_write(path, data)
        with patch.object(load_data, "_atomic_write", side_effect=publish):
            with self.assertRaises(OSError):
                self.install()
        self.assertTrue(self.snapshot() == before)
        self.assertFalse((self.folder / "dataset_manifest.json").exists())
        self.assertEqual((self.folder / "raw.csv").read_bytes(), self.original_files["raw.csv"])

    def test_failure_after_commit_also_restores_previous_dataset(self):
        before = self.snapshot()
        real_unlink = Path.unlink
        failed = False
        def unlink(path, *args, **kwargs):
            nonlocal failed
            if path == self.folder / load_data.STUDY_JOURNAL and not failed:
                failed = True
                raise OSError("Synthetic finalization failure")
            return real_unlink(path, *args, **kwargs)
        with patch.object(Path, "unlink", new=unlink):
            with self.assertRaises(OSError):
                self.install()
        self.assertTrue(self.snapshot() == before)
        self.assert_original_files()

    def test_interrupted_install_recovery_restores_files_and_database(self):
        before = self.snapshot()
        backup = load_data.backup_local_data(self.folder, self.db)
        details = {"backup": str(backup), "database": str(self.db),
                   "files_present": {name: True for name in load_data.STUDY_FILES}}
        (self.folder / load_data.STUDY_JOURNAL).write_text(json.dumps(details), encoding="utf-8")
        with closing(sqlite3.connect(self.db)) as conn:
            conn.execute("DELETE FROM records")
            conn.commit()
        (self.folder / "raw.csv").write_text("interrupted publication", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "interrupted"):
            self.install()
        load_data.recover_study(self.folder, self.db, True)
        self.assertTrue(self.snapshot() == before)
        self.assert_original_files()

    def test_failed_recovery_keeps_journal_for_an_explicit_retry(self):
        before = self.snapshot()
        real_write = load_data._atomic_write
        def publish(path, data):
            if path.name == "raw.csv":
                raise OSError("Synthetic sustained file failure")
            return real_write(path, data)
        with patch.object(load_data, "_atomic_write", side_effect=publish):
            with self.assertRaisesRegex(RuntimeError, "automatic recovery failed"):
                self.install()
        self.assertTrue((self.folder / load_data.STUDY_JOURNAL).exists())
        load_data.recover_study(self.folder, self.db, True)
        self.assertTrue(self.snapshot() == before)
        self.assert_original_files()

    def test_changes_after_backup_are_preserved_and_cancel_installation(self):
        real_backup = load_data.backup_local_data
        changed = None
        def backup(folder, db):
            nonlocal changed
            result = real_backup(folder, db)
            with closing(sqlite3.connect(db)) as conn:
                add_record(conn, record(place="A later edit"))
            changed = self.snapshot()
            return result
        with patch.object(load_data, "backup_local_data", side_effect=backup):
            with self.assertRaisesRegex(ValueError, "changed after backup"):
                self.install()
        self.assertTrue(self.snapshot() == changed)
        self.assert_original_files()
