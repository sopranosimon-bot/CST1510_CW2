"""Week 10: back up local data, migrate accounts, and explicitly import CSV."""

import argparse
import shutil
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from app_model.db import connect_database, database_path
from app_model.records import count_records, load_csv, records_table_exists
from app_model.schema import create_user_table
from app_model.users import migrate_users_file

DATA_FOLDER = Path(__file__).resolve().parent / "DATA"


def backup_local_data(data_folder, db_path):
    """Copy source files and take a consistent SQLite backup before any migration."""
    data_folder, db_path = Path(data_folder), Path(db_path)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    destination = data_folder / "backups" / stamp
    destination.mkdir(parents=True, exist_ok=False)
    for name in ("raw.csv", "users.txt"):
        source = data_folder / name
        if source.is_file():
            shutil.copy2(source, destination / name)
    if db_path.is_file():
        with closing(sqlite3.connect(db_path.resolve().as_uri() + "?mode=ro", uri=True)) as source:
            with closing(sqlite3.connect(destination / "app.db")) as target:
                source.backup(target)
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-folder", type=Path, default=DATA_FOLDER)
    parser.add_argument("--database", type=Path, default=None)
    parser.add_argument(
        "--replace-records", action="store_true",
        help="Replace all record edits with raw.csv after making a local backup.",
    )
    args = parser.parse_args()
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
