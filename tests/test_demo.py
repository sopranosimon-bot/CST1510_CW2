"""Cloud startup and isolation checks using disposable filesystem fixtures."""

import hashlib
import json
import os
import shutil
import sqlite3
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import fetch_data
from app_model import demo
from app_model.records import add_record
from app_model.schema import create_user_table
from tests.helpers import record
from tests.test_study import SyntheticApi, event

PROJECT = Path(__file__).resolve().parents[1]


class DemoFixture:
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.data = self.root / 'DATA'
        self.data.mkdir()
        events = [event(str(i), fetch_data.START_MS + i * 1000, mag=mag)
                  for i, mag in enumerate((4.0, 5.0, 7.0))]
        for item, depth in zip(events, (2.0, 8.0, 20.0)):
            item['geometry']['coordinates'][2] = depth
        with patch('fetch_data.requests.get', side_effect=SyntheticApi(events)):
            self.table, manifest = fetch_data.download_study()
        raw = self.table.to_csv(index=False, lineterminator='\n').encode()
        manifest['csv_sha256'] = hashlib.sha256(raw).hexdigest()
        (self.data / 'raw.csv').write_bytes(raw)
        (self.data / 'dataset_manifest.json').write_text(json.dumps(manifest), encoding='utf-8')
        self.local = self.data / 'app.db'
        with closing(sqlite3.connect(self.local)) as conn:
            create_user_table(conn)
            add_record(conn, record(place='Local fixture only', mag=9.0))
        self.legacy = self.data / 'users.txt'
        self.legacy.write_text('Synthetic private-file sentinel; never read by demo', encoding='utf-8')
        self.protected = {path: path.read_bytes() for path in (self.local, self.legacy)}
        for guard in [patch.object(demo, 'PROJECT_ROOT', self.root),
                      patch.dict(os.environ, {'CST1510_DB_PATH': str(self.local)}),
                      patch('requests.get', side_effect=AssertionError('No network in demo startup')),
                      patch('app_model.users.read_users_file', side_effect=AssertionError('No legacy accounts')),
                      patch('load_data.run_migration', side_effect=AssertionError('No local migration')),
                      patch('load_data.backup_local_data', side_effect=AssertionError('No local backup'))]:
            guard.start()
            self.addCleanup(guard.stop)

    def tearDown(self):
        for path, before in self.protected.items():
            self.assertTrue(path.read_bytes() == before, 'Local fixture was changed')

    def query_demo(self, sql):
        with closing(sqlite3.connect(demo.demo_database_path().as_uri() + '?mode=ro', uri=True)) as conn:
            return conn.execute(sql).fetchall()


class DemoStartupChecks(DemoFixture, unittest.TestCase):
    def test_absent_database_uses_public_validation_and_existing_loader_without_accounts(self):
        with patch.object(demo, 'load_csv', wraps=demo.load_csv) as loader:
            quakes = demo.get_demo_earthquakes()
        self.assertEqual([quake.to_dict() for quake in quakes], self.table.to_dict('records'))
        loader.assert_called_once()
        self.assertEqual(loader.call_args.args[1], self.data / 'raw.csv')
        self.assertEqual(self.query_demo('SELECT COUNT(*) FROM users'), [(0,)])
        self.assertEqual(self.query_demo('PRAGMA integrity_check'), [('ok',)])
        self.assertEqual(os.environ['CST1510_DB_PATH'], str(self.local))
        self.assertEqual(list((self.root / '.cloud_demo').iterdir()), [demo.demo_database_path()])

    def test_real_committed_public_snapshot_imports_all_458_records_in_temporary_database(self):
        for name in ('raw.csv', 'dataset_manifest.json'):
            shutil.copyfile(PROJECT / 'DATA' / name, self.data / name)
        quakes = demo.get_demo_earthquakes()
        self.assertEqual(len(quakes), 458)
        self.assertEqual(max(quake.mag for quake in quakes), 7.8)
        self.assertEqual(min(quake.time for quake in quakes), '2023-02-03 11:05:09')
        self.assertEqual(max(quake.time for quake in quakes), '2023-02-28 23:32:10')

    def test_reruns_use_closed_read_only_connections_without_reinitializing(self):
        path = demo.ensure_demo_database()
        before, opened = path.read_bytes(), []
        connect = sqlite3.connect

        def read_only(*args, **kwargs):
            self.assertTrue(args[0].endswith('?mode=ro'))
            conn = connect(*args, **kwargs)
            opened.append(conn)
            with self.assertRaises(sqlite3.OperationalError):
                conn.execute('DELETE FROM records')
            return conn

        with patch.object(demo, 'load_csv', side_effect=AssertionError('No reload')):
            with patch.object(demo, 'read_study_candidate', side_effect=AssertionError('No reseed')):
                with patch('sqlite3.connect', side_effect=read_only):
                    self.assertEqual(len(demo.get_demo_earthquakes()), 3)
                    self.assertEqual(len(demo.get_demo_earthquakes()), 3)
        for conn in opened:
            with self.assertRaises(sqlite3.ProgrammingError):
                conn.execute('SELECT 1')
        self.assertTrue(path.read_bytes() == before)

    def test_restart_preserves_existing_changes_and_an_intentionally_empty_table(self):
        path = demo.ensure_demo_database()
        for sql, count in [('UPDATE records SET mag = 7.9 WHERE rowid = 1', 3),
                           ('DELETE FROM records', 0)]:
            with closing(sqlite3.connect(path)) as conn:
                with conn:
                    conn.execute(sql)
            before = path.read_bytes()
            self.assertEqual(len(demo.get_demo_earthquakes()), count)
            self.assertTrue(path.read_bytes() == before)

    def test_loss_of_demo_database_recreates_only_the_public_seed(self):
        path = demo.ensure_demo_database()
        path.unlink()
        self.assertEqual([q.to_dict() for q in demo.get_demo_earthquakes()], self.table.to_dict('records'))
        self.assertEqual(self.query_demo('SELECT COUNT(*) FROM users'), [(0,)])

    def test_corrupt_existing_file_is_reported_and_never_overwritten(self):
        path = demo.demo_database_path()
        path.parent.mkdir()
        path.write_bytes(b'Not a SQLite database')
        before = path.read_bytes()
        with self.assertRaises(sqlite3.DatabaseError):
            demo.get_demo_earthquakes()
        self.assertTrue(path.read_bytes() == before)

    def test_existing_hard_link_to_local_database_is_rejected_without_mutation(self):
        path = demo.demo_database_path()
        path.parent.mkdir()
        os.link(self.local, path)
        with self.assertRaisesRegex(ValueError, 'not an initialized'):
            demo.get_demo_earthquakes()

    def test_redirected_demo_directory_is_rejected_before_writes(self):
        resolve = Path.resolve

        def redirected(path, *args, **kwargs):
            if path == self.root / '.cloud_demo':
                return self.data
            return resolve(path, *args, **kwargs)

        with patch.object(Path, 'resolve', redirected):
            with self.assertRaisesRegex(ValueError, 'redirected'):
                demo.ensure_demo_database()
        self.assertFalse((self.root / '.cloud_demo').exists())

    def test_missing_records_table_fails_closed_without_repair(self):
        path = demo.ensure_demo_database()
        with closing(sqlite3.connect(path)) as conn:
            conn.execute('DROP TABLE records')
            conn.commit()
        before = path.read_bytes()
        with self.assertRaisesRegex(ValueError, 'schema'):
            demo.get_demo_earthquakes()
        self.assertTrue(path.read_bytes() == before)

    def test_existing_demo_with_accounts_is_rejected_and_not_reset(self):
        path = demo.ensure_demo_database()
        with closing(sqlite3.connect(path)) as conn:
            conn.execute("INSERT INTO users (username, password_hash) VALUES (?, ?)",
                         ('Synthetic', 'Synthetic invalid credential'))
            conn.commit()
        before = path.read_bytes()
        with self.assertRaisesRegex(ValueError, 'must not contain accounts'):
            demo.get_demo_earthquakes()
        self.assertTrue(path.read_bytes() == before)

    def test_tampered_csv_or_missing_manifest_never_creates_a_database(self):
        raw = self.data / 'raw.csv'
        raw.write_bytes(raw.read_bytes() + b'\n')
        with self.assertRaises(ValueError):
            demo.ensure_demo_database()
        self.assertFalse((self.root / '.cloud_demo').exists())
        (self.data / 'dataset_manifest.json').unlink()
        with self.assertRaises(FileNotFoundError):
            demo.ensure_demo_database()
        self.assertFalse((self.root / '.cloud_demo').exists())

    def test_loader_and_publication_failures_leave_no_partial_live_database(self):
        for name in ('load_csv', 'os.link'):
            with self.subTest(failure=name):
                with patch('app_model.demo.' + name, side_effect=OSError('Synthetic failure')):
                    with self.assertRaises(OSError):
                        demo.ensure_demo_database()
                self.assertFalse(demo.demo_database_path().exists())
                self.assertEqual(list((self.root / '.cloud_demo').iterdir()), [])

    def test_source_change_after_validation_is_detected_before_publication(self):
        loader = demo.load_csv

        def changed_source(conn, path):
            frame = self.table.copy()
            frame.loc[0, 'mag'] = 4.1
            frame.to_csv(path, index=False, lineterminator='\n')
            return loader(conn, path)

        with patch.object(demo, 'load_csv', side_effect=changed_source):
            with self.assertRaisesRegex(ValueError, 'validated source'):
                demo.ensure_demo_database()
        self.assertFalse(demo.demo_database_path().exists())

    def test_concurrent_first_starts_publish_one_complete_database(self):
        barrier = threading.Barrier(2, timeout=10)
        loader = demo.load_csv

        def concurrent_load(conn, path):
            count = loader(conn, path)
            barrier.wait()
            return count

        with patch.object(demo, 'load_csv', side_effect=concurrent_load):
            with ThreadPoolExecutor(max_workers=2) as executor:
                results = list(executor.map(lambda _: demo.get_demo_earthquakes(), range(2)))
        self.assertEqual([len(rows) for rows in results], [3, 3])
        self.assertEqual(self.query_demo('SELECT COUNT(*) FROM records'), [(3,)])
        self.assertEqual(list((self.root / '.cloud_demo').iterdir()), [demo.demo_database_path()])
