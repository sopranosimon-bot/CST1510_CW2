"""Week 10: back up local data, migrate accounts, and explicitly import CSV."""

import argparse
import json
import os
import shutil
import sqlite3
import tempfile
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from app_model.db import connect_database, database_path
from app_model.records import COLUMNS, count_records, get_columns, load_csv, records_table_exists
from app_model.schema import create_user_table
from app_model.users import migrate_users_file

DATA_FOLDER = Path(__file__).resolve().parent / "DATA"
STUDY_FILES = ("raw.csv", "dataset_manifest.json")
STUDY_JOURNAL = ".study-install.json"


def database_snapshot(conn, exclude_records=False):
    """Private comparison only: callers must never print this snapshot."""
    schema = conn.execute(
        "SELECT type, name, tbl_name, sql FROM sqlite_master ORDER BY type, name"
    ).fetchall()
    tables = {}
    for name, in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name"):
        if exclude_records and name == "records":
            continue
        quoted = '"' + name.replace('"', '""') + '"'
        try:
            rows = conn.execute(f"SELECT rowid, * FROM {quoted} ORDER BY rowid").fetchall()
        except sqlite3.OperationalError:
            rows = conn.execute(f"SELECT * FROM {quoted}").fetchall()
        tables[name] = rows
    return schema, tables, conn.execute("PRAGMA user_version").fetchone()


def backup_local_data(data_folder, db_path):
    """Copy source files and take a consistent SQLite backup before any migration."""
    data_folder, db_path = Path(data_folder), Path(db_path)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    destination = data_folder / "backups" / stamp
    destination.mkdir(parents=True, exist_ok=False)
    for name in ("raw.csv", "users.txt", "dataset_manifest.json"):
        source = data_folder / name
        if source.is_file():
            shutil.copy2(source, destination / name)
            if source.read_bytes() != (destination / name).read_bytes():
                raise OSError("Source-file backup verification failed.")
    if db_path.is_file():
        with closing(sqlite3.connect(db_path.resolve().as_uri() + "?mode=ro", uri=True)) as source:
            with closing(sqlite3.connect(destination / "app.db")) as target:
                source.backup(target)
                if (target.execute("PRAGMA integrity_check").fetchall() != [("ok",)]
                        or database_snapshot(source) != database_snapshot(target)):
                    raise ValueError("SQLite backup verification failed.")
    return destination


def run_migration(data_folder=DATA_FOLDER, db_path=None, replace_records=False):
    """Safe repeated runs: add missing users and retain an existing records table."""
    data_folder = Path(data_folder)
    target = database_path(db_path)
    backup = backup_local_data(data_folder, target)
    with closing(connect_database(target)) as conn:
        create_user_table(conn)
        loaded = None
        if replace_records or not records_table_exists(conn):
            loaded = load_csv(conn, data_folder / "raw.csv")
        added = migrate_users_file(conn, data_folder / "users.txt")
        total = count_records(conn)
    return {"backup": backup, "records_loaded": loaded, "records": total, "users_added": added}


def _file_bytes(path):
    return path.read_bytes() if path.exists() else None


def _atomic_write(path, data):
    """Publish one file by rename on its own filesystem; not a DB transaction."""
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".study-", suffix=".tmp",
                                     delete=False) as stream:
        temporary = Path(stream.name)
        try:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        except BaseException:
            stream.close()
            temporary.unlink(missing_ok=True)
            raise
    try:
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def recover_study(data_folder=DATA_FOLDER, db_path=None, streamlit_stopped=False):
    """Restore the verified pre-install backup after an interrupted installation."""
    if not streamlit_stopped:
        raise ValueError("Stop Streamlit before recovering the dataset.")
    folder, target = Path(data_folder).resolve(), database_path(db_path).resolve()
    journal = folder / STUDY_JOURNAL
    details = json.loads(journal.read_text(encoding="utf-8"))
    backup = Path(details["backup"]).resolve()
    if (not backup.is_relative_to(folder / "backups")
            or details["database"] != str(target) or not target.is_file()):
        raise ValueError("Recovery journal does not match this database and backup folder.")
    originals = {name: (backup / name).read_bytes() if details["files_present"][name] else None
                 for name in STUDY_FILES}
    with closing(sqlite3.connect((backup / "app.db").as_uri() + "?mode=ro", uri=True)) as source:
        if source.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise ValueError("Recovery database failed integrity verification.")
        with closing(sqlite3.connect(target.as_uri() + "?mode=rw", uri=True, timeout=10)) as conn:
            source.backup(conn)
            if database_snapshot(conn) != database_snapshot(source):
                raise ValueError("Database recovery could not be verified.")
    for name, content in originals.items():
        if content is None:
            (folder / name).unlink(missing_ok=True)
        else:
            _atomic_write(folder / name, content)
        if _file_bytes(folder / name) != content:
            raise OSError("Dataset file recovery could not be verified.")
    journal.unlink()
    return backup


def install_study(candidate, data_folder=DATA_FOLDER, db_path=None, streamlit_stopped=False):
    """Replace only records, publishing files before commit with explicit recovery.

    load_csv/add_record commit internally, so this operation deliberately uses
    its own DELETE/INSERT transaction after the existing record validation.
    """
    from fetch_data import read_study_candidate

    if not streamlit_stopped:
        raise ValueError("Stop Streamlit and confirm --streamlit-stopped before replacement.")
    folder, target = Path(data_folder).resolve(), database_path(db_path).resolve()
    journal = folder / STUDY_JOURNAL
    if journal.exists():
        raise ValueError("An interrupted study install needs --recover-study before proceeding.")
    if not target.is_file():
        raise ValueError("The existing application database is required; no database was created.")
    table, manifest = read_study_candidate(candidate)
    csv_bytes = table.to_csv(index=False, lineterminator="\n").encode("utf-8")
    manifest_bytes = (json.dumps(manifest, indent=2, ensure_ascii=False, allow_nan=False)
                      + "\n").encode("utf-8")
    original_files = {name: _file_bytes(folder / name) for name in STUDY_FILES}
    original_users_file = _file_bytes(folder / "users.txt")
    backup = backup_local_data(folder, target)
    journal_written = False
    try:
        with closing(sqlite3.connect(target.as_uri() + "?mode=rw", uri=True, timeout=10)) as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                with closing(sqlite3.connect((backup / "app.db").as_uri() + "?mode=ro", uri=True)) as saved:
                    if database_snapshot(conn) != database_snapshot(saved):
                        raise ValueError("Database changed after backup; replacement was cancelled.")
                if any(_file_bytes(folder / n) != data for n, data in original_files.items()):
                    raise ValueError("Dataset files changed after backup; replacement was cancelled.")
                if not records_table_exists(conn) or get_columns(conn) != COLUMNS:
                    raise ValueError("The existing records schema must match the seven application columns.")
                protected = database_snapshot(conn, exclude_records=True)
                users_count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
                details = {"backup": str(backup), "database": str(target),
                           "files_present": {n: data is not None for n, data in original_files.items()}}
                _atomic_write(journal, (json.dumps(details, indent=2) + "\n").encode("utf-8"))
                journal_written = True
                values = [tuple(row[c] for c in COLUMNS) for row in table.to_dict("records")]
                conn.execute("DELETE FROM records")
                conn.executemany(
                    """INSERT INTO records
                       (time, place, mag, mag_type, depth_km, significance, tsunami)
                       VALUES (?, ?, ?, ?, ?, ?, ?)""", values,
                )
                if conn.execute("SELECT * FROM records ORDER BY rowid").fetchall() != values:
                    raise ValueError("Inserted records do not match the validated candidate.")
                if database_snapshot(conn, exclude_records=True) != protected:
                    raise ValueError("A non-record table or schema changed; replacement was cancelled.")
                if _file_bytes(folder / "users.txt") != original_users_file:
                    raise ValueError("The private account file changed during installation.")
                _atomic_write(folder / "raw.csv", csv_bytes)
                _atomic_write(folder / "dataset_manifest.json", manifest_bytes)
                conn.commit()
            except BaseException:
                conn.rollback()
                raise
        journal.unlink()
    except BaseException:
        if journal_written:
            try:
                recover_study(folder, target, streamlit_stopped=True)
            except Exception:
                raise RuntimeError(
                    "Installation and automatic recovery failed. Keep Streamlit stopped; "
                    "use --recover-study --streamlit-stopped with the retained recovery journal."
                ) from None
        raise
    return {"backup": backup, "records": len(table), "users": users_count,
            "accounts_preserved": True, "users_file_preserved": True, "manifest": manifest}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-folder", type=Path, default=DATA_FOLDER)
    parser.add_argument("--database", type=Path, default=None)
    parser.add_argument(
        "--replace-records", action="store_true",
        help="Replace all record edits with raw.csv after making a local backup.",
    )
    study = parser.add_mutually_exclusive_group()
    study.add_argument("--study", action="store_true", help="Stage and install the Turkey-Syria study; no migration.")
    study.add_argument("--study-candidate", type=Path, help="Install an already validated study candidate directory.")
    study.add_argument("--recover-study", action="store_true", help="Recover an interrupted study installation.")
    parser.add_argument("--streamlit-stopped", action="store_true", help="Confirm Streamlit is stopped for replacement/recovery.")
    args = parser.parse_args(argv)
    if args.study or args.study_candidate or args.recover_study:
        if args.replace_records or not args.streamlit_stopped:
            parser.error("Study installation/recovery requires --streamlit-stopped and cannot use --replace-records.")
        try:
            if args.recover_study:
                backup = recover_study(args.data_folder, args.database, True)
                print(f"Previous dataset restored from {backup}")
                return 0
            from fetch_data import stage_study
            candidate = stage_study(args.data_folder) if args.study else args.study_candidate
            result = install_study(candidate, args.data_folder, args.database, True)
        except (OSError, ValueError, KeyError, sqlite3.Error, RuntimeError) as exc:
            message = str(exc) if isinstance(exc, (ValueError, RuntimeError)) else type(exc).__name__
            print(f"Study installation failed: {message}")
            print("Keep Streamlit stopped if a DATA/.study-install.json recovery journal remains.")
            return 1
        print(f"Verified backup: {result['backup']}")
        print(f"Installed {result['records']} earthquakes; preserved {result['users']} account(s).")
        print("Accounts, roles, stored hashes, schema and other tables were compared privately and preserved.")
        print("users.txt was preserved; no migration ran.")
        return 0
    try:
        result = run_migration(args.data_folder, args.database, args.replace_records)
    except (OSError, UnicodeError, ValueError, sqlite3.Error):
        print("Import failed. Check CSV fields, account-file encoding and file permissions.")
        print("Original CSV/accounts are preserved; any backup is in DATA/backups.")
        return 1
    print(f"Backup created: {result['backup']}")
    if result["records_loaded"] is None:
        print(f"Kept {result['records']} existing records; edits were not reset.")
    else:
        print(f"Loaded {result['records_loaded']} records from CSV.")
    print(f"Migrated {result['users_added']} new account(s); existing accounts were not replaced.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
