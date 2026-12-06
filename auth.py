"""
auth.py - Week 9: register and log in from the terminal.

Passwords are hashed with bcrypt. Users are kept in DATA/users.txt, one per line: username,hash

Run it:  python auth.py
"""

from pathlib import Path
from getpass import getpass

from app_model.users import (
    LOGIN_FAILED,
    generate_hash,
    is_valid_hash,
    read_users_file,
    validate_password,
    validate_username,
)

USERS_FILE = Path(__file__).parent / "DATA" / "users.txt"


def user_exists(username, path=USERS_FILE):
    """Ignore malformed legacy rows instead of failing on a split."""
    return any(name.lower() == username.strip().lower()
               for name, _ in read_users_file(path))


def register_user(username, password, path=USERS_FILE):
    """Add a new user. Returns (True or False, a message)."""
    error = validate_username(username) or validate_password(password)
    if error:
        return False, error
    username, path = username.strip(), Path(path)
    try:
        if user_exists(username, path):
            return False, "That username is already taken."
        original = path.read_bytes() if path.exists() else b""
        try:
            original.decode("utf-8-sig")
            encoding = "utf-8"
        except UnicodeDecodeError:
            encoding = "cp1252"
        separator = "\n" if original and not original.endswith((b"\n", b"\r")) else ""
        entry = f"{separator}{username},{generate_hash(password)}\n"
        entry.encode(encoding)  # Validate before opening the file for append.
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding=encoding, newline="") as file:
            file.write(entry)
    except (OSError, UnicodeError):
        return False, "Account storage could not be read or written."
    return True, "Registered. You can log in now."


def login_user(username, password, path=USERS_FILE):
    """Check a username and password. Returns (True or False, a message)."""
    if not isinstance(username, str):
        return False, LOGIN_FAILED
    try:
        for stored_name, stored_hash in read_users_file(path):
            if stored_name.lower() == username.strip().lower():
                if is_valid_hash(password, stored_hash):
                    return True, "Welcome back!"
    except (OSError, UnicodeError):
        pass
    return False, LOGIN_FAILED


def main():
    """A small menu to try it out."""
    while True:
        print("\n1. Register\n2. Log in\n3. Exit")
        choice = input("> ")
        if choice == "3":
            print("Goodbye!")
            break
        if choice in ("1", "2"):
            name = input("Username: ")
            password = getpass("Password: ")
            if choice == "1":
                ok, message = register_user(name, password)
            else:
                ok, message = login_user(name, password)
            print(("OK: " if ok else "NO: ") + message)


if __name__ == "__main__":
    main()
