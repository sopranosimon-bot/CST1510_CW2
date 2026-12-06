"""Week 10: the lecturer's users table and the seven earthquake columns."""


def create_user_table(conn):
    with conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE COLLATE NOCASE,
                password_hash TEXT NOT NULL,
                role TEXT DEFAULT 'user'
            )
        """)


def create_record_table(conn):
    """Leave rowid implicit, as in the lecturer's records table."""
    conn.execute("""
        CREATE TABLE IF NOT EXISTS records (
            time TEXT NOT NULL,
            place TEXT NOT NULL,
            mag REAL NOT NULL,
            mag_type TEXT NOT NULL,
            depth_km REAL NOT NULL,
            significance INTEGER NOT NULL CHECK (significance >= 0),
            tsunami INTEGER NOT NULL CHECK (tsunami IN (0, 1))
        )
    """)
