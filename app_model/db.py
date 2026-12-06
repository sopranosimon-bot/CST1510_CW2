"""Week 10: one place to configure and open a SQLite connection."""

import os
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "DATA" / "app.db"


def database_path(path=None):
    """The environment override lets tests use a completely separate database."""
    return Path(path if path is not None else os.environ.get("CST1510_DB_PATH", DB_PATH))


def connect_database(path=None):
    """Return a connection. The caller must close it (with alone does not close)."""
    if str(path) == ":memory:":
        return sqlite3.connect(":memory:", timeout=10)
    target = database_path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    return sqlite3.connect(target, timeout=10)
