"""Isolated, public-data-only startup for the read-only cloud demo."""

import os
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path

from app_model.records import COLUMNS, get_columns, get_earthquakes, load_csv, records_table_exists
from app_model.schema import create_user_table
from fetch_data import read_study_candidate

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEMO_APPLICATION_ID = 0x43535444  # Identifies a database made by this demo loader.


def demo_database_path():
    """Fixed path: no environment, query parameter or session can select a DB."""
    root = PROJECT_ROOT.resolve()
    folder = root / ".cloud_demo"
    target = folder / "app.db"
    # Refuse a redirected directory/file, including Windows junctions.
    if folder.is_symlink() or folder.resolve() != folder or target.is_symlink():
        raise ValueError("The demo database location must not be redirected.")
    if target.resolve() != target:
        raise ValueError("The demo database location must not be redirected.")
    return target


def ensure_demo_database():
    """Publish a complete new demo DB only if absent; never replace a file.

    Each concurrent first visitor may build a private temporary database.
    os.link publishes one complete file without overwriting another visitor's
    winner. A failed/interrupted build is never the live database.
    """
    target = demo_database_path()
    if target.exists():
        return target

    source = PROJECT_ROOT.resolve() / "DATA"
    table, _manifest = read_study_candidate(source)  # Local validation, no API call.
    expected = list(table.itertuples(index=False, name=None))
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=target.parent, prefix="build-", suffix=".db",
                                     delete=False) as stream:
        temporary = Path(stream.name)
    try:
        with closing(sqlite3.connect(temporary.as_uri() + "?mode=rw", uri=True)) as conn:
            create_user_table(conn)  # Empty schema only: no migration or accounts.
            load_csv(conn, source / "raw.csv")
            # Also catch a source change between provenance validation and loading.
            if conn.execute("SELECT * FROM records ORDER BY rowid").fetchall() != expected:
                raise ValueError("The loaded demo does not match its validated source.")
            if conn.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise ValueError("The new demo database failed its integrity check.")
            conn.execute(f"PRAGMA application_id = {DEMO_APPLICATION_ID}")
            conn.commit()
        # Recheck path isolation before publication. os.link never replaces target.
        target = demo_database_path()
        try:
            os.link(temporary, target)
        except FileExistsError:
            pass  # Another startup finished first; its existing DB is preserved.
    finally:
        temporary.unlink(missing_ok=True)
    return demo_database_path()


def get_demo_earthquakes():
    """Initialize if absent, then read/validate with a closed read-only connection."""
    target = ensure_demo_database()
    with closing(sqlite3.connect(target.as_uri() + "?mode=ro", uri=True, timeout=10)) as conn:
        if conn.execute("PRAGMA application_id").fetchone()[0] != DEMO_APPLICATION_ID:
            raise ValueError("This file is not an initialized cloud-demo database.")
        if not records_table_exists(conn) or get_columns(conn) != COLUMNS:
            raise ValueError("The demo records schema is invalid.")
        if conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] != 0:
            raise ValueError("The public read-only demo must not contain accounts.")
        if conn.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise ValueError("The demo database failed its integrity check.")
        return get_earthquakes(conn)
