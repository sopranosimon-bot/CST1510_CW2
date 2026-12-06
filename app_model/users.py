"""Week 10: bcrypt authentication, user SQL and non-destructive migration."""

import re
import sqlite3
from pathlib import Path

import bcrypt

LOGIN_FAILED = "Wrong username or password."


def validate_username(username):
    if not isinstance(username, str):
        return "Username must be text."
    if not username.strip() or any(char in username for char in ",\r\n\x00"):
        return "Username cannot be empty or contain commas or line breaks."
    return None


def validate_password(password):
    if not isinstance(password, str) or len(password) < 8:
        return "Password must be at least 8 characters."
    try:
        if len(password.encode("utf-8")) > 72:
            return "Password must be at most 72 UTF-8 bytes."
    except UnicodeError:
        return "Password contains invalid text."
    return None


def generate_hash(password):
    """Return bcrypt text, using a fresh random salt."""
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def is_bcrypt_hash(hashed):
    """Reject malformed stored values without displaying them."""
    if not isinstance(hashed, str):
        return False
    match = re.fullmatch(r"\$2[aby]\$(\d{2})\$[./A-Za-z0-9]{53}", hashed)
    return match is not None and 4 <= int(match.group(1)) <= 31


def is_valid_hash(password, hashed):
    """Malformed stored data or oversized input fails closed, without a traceback."""
    if not isinstance(password, str) or not is_bcrypt_hash(hashed):
        return False
    try:
        encoded = password.encode("utf-8")
        return len(encoded) <= 72 and bcrypt.checkpw(encoded, hashed.encode("utf-8"))
    except (ValueError, TypeError, UnicodeError):
        return False


def read_users_file(path):
    """Read valid legacy rows; skip corrupt lines without altering the source.

    Older Windows auth.py used the default ANSI encoding. Accept that encoding
    as a fallback, while writing any new legacy entries explicitly as UTF-8.
    """
    path = Path(path)
    if not path.exists():
        return []
    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1252")
    users = []
    for line in text.splitlines():
        name, separator, hashed = line.strip().partition(",")
        name = name.strip()
        if separator and validate_username(name) is None and is_bcrypt_hash(hashed):
            users.append((name, hashed))
    return users


def add_user(conn, username, password_hash, role="user"):
    """Insert one user; duplicate names raise sqlite3.IntegrityError."""
    error = validate_username(username)
    if error:
        raise ValueError(error)
    if not is_bcrypt_hash(password_hash):
        raise ValueError("Invalid stored credential format.")
    if role not in ("user", "admin"):
        raise ValueError("Unknown role.")
    with conn:
        conn.execute(
            "INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)",
            (username.strip(), password_hash, role),
        )


def get_user(conn, username):
    return conn.execute(
        "SELECT id, username, password_hash, role FROM users WHERE username = ?",
        (username.strip(),),
    ).fetchone()


def get_all_users(conn):
    """Internal helper: never display these rows in the Streamlit application."""
    return conn.execute(
        "SELECT id, username, password_hash, role FROM users ORDER BY id"
    ).fetchall()


def update_role(conn, username, new_role):
    if new_role not in ("user", "admin"):
        raise ValueError("Unknown role.")
    with conn:
        conn.execute("UPDATE users SET role = ? WHERE username = ?",
                     (new_role, username.strip()))


def delete_user(conn, username):
    with conn:
        conn.execute("DELETE FROM users WHERE username = ?", (username.strip(),))


def register_user(conn, username, password):
    """Keep the lecturer's (ok, message) interface."""
    error = validate_username(username) or validate_password(password)
    if error:
        return False, error
    try:
        add_user(conn, username, generate_hash(password))
    except sqlite3.IntegrityError:
        return False, "That username is already taken."
    return True, "Registered. You can log in now."


def login_user(conn, username, password):
    if not isinstance(username, str):
        return False, LOGIN_FAILED
    user = get_user(conn, username)
    if user is not None and is_valid_hash(password, user[2]):
        return True, "Welcome back!"
    return False, LOGIN_FAILED


def migrate_users_file(conn, path):
    """Preserve hashes exactly; existing case-insensitive names are never replaced."""
    users = read_users_file(path)
    added = 0
    with conn:
        for name, hashed in users:
            cursor = conn.execute(
                """INSERT INTO users (username, password_hash, role)
                   VALUES (?, ?, ?)
                   ON CONFLICT(username) DO NOTHING""",
                (name, hashed, "user"),
            )
            added += cursor.rowcount
    return added
