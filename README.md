# CST1510 CW2 — Earthquake data and authentication

This coursework project uses USGS earthquake data, bcrypt authentication and SQLite. The Streamlit application supports account registration, login, a protected earthquake table, inclusive minimum-magnitude filtering, selected-earthquake summaries and logout. Charts and record-management forms remain to be implemented.

## Setup and run (Windows PowerShell)

Open this project folder in VS Code. With the existing virtual environment and prepared database, run:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run main.py
```

For a fresh checkout, first install Python 3.12 and create `.venv` with that installation's `python.exe -m venv .venv`, then install the requirements above. Private accounts and databases are deliberately not included in Git.

## Explicit local database setup

The default database is `DATA/app.db`; `CST1510_DB_PATH` can select another path. Login and earthquake queries use read-only connections. Only a submitted registration form opens a separate, short-lived writable connection in existing-file mode. Connections are closed on success and failure. Startup and ordinary reruns do not import data or create accounts, tables or databases.

For an unprepared checkout, run the loader explicitly:

```powershell
.\.venv\Scripts\python.exe -B load_data.py
```

The loader backs up source data and any existing database under the ignored `DATA/backups/` folder, validates the seven-column CSV and loads it when the records table is absent. Repeated default runs preserve existing records and edits. The optional `--replace-records` flag deliberately replaces all records with the validated CSV after backup; do not use it to launch the application.

Existing valid `DATA/users.txt` accounts are migrated with their original bcrypt hashes; existing database usernames are not replaced. Source CSV/account files remain unchanged. After database setup, use **Create account** beneath the login form to register an ordinary user directly in SQLite, then log in. Confirm the password; it must contain at least eight characters and at most 72 UTF-8 bytes. Registration clears both password fields and does not automatically log you in. The legacy `auth.py` menu still writes file-based accounts, which require an explicit loader run to migrate. Browser registration awaits the user's manual check; automated AppTest verification is recorded in `ASSISTANCE_LOG.md`.

## Week 8

`fetch_data.py` requests up to 500 earthquakes of magnitude 2.5 or greater from the USGS API. It flattens JSON, selects seven columns, converts timestamps, extracts depth and drops invalid rows. It saves `DATA/raw.csv` without a pandas index. Requests use a timeout and handle network/HTTP/JSON failures; a refresh with fewer than 50 usable records preserves the existing CSV. Run this script only when intentionally refreshing the public dataset.

Columns: `time`, `place`, `mag`, `mag_type`, `depth_km`, `significance`, `tsunami`. `mag` and `depth_km` are numeric; `mag_type` is a grouping category. The dataset should contain at least 50 rows after cleaning; the live row count can change.

## Week 9

`auth.py` provides a Register / Log in / Exit menu. Registration checks username validity, case-insensitive duplicates and a minimum password length of eight characters. bcrypt generates a random salt for each hash. Login verifies the supplied password with `checkpw`; hashes are not decrypted. Both registration and login return `(success, message)`.

Legacy accounts persist in `DATA/users.txt`, created on first registration. Only usernames and password hashes are stored. This file is ignored by Git. Unknown usernames and wrong passwords produce the same failure message. The Streamlit application authenticates against the SQLite users table, not directly against this legacy file.

`app_model/` contains database, schema, authentication, session and record helpers. `get_earthquakes(conn)` adapts database records into `Earthquake` objects. `main.py` uses their `meets_magnitude()`, `to_dict()` and `summary()` methods for the protected view. Backend record-management functions exist, but no editing interface is provided.

## Verification

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
git check-ignore -v DATA/users.txt
```

Tests use temporary files/databases and synthetic accounts; AppTest selects its database through `CST1510_DB_PATH` and restores the environment afterward. They do not use the real account or change the real DATA files. `ASSISTANCE_LOG.md` records actual automated results and distinguishes user-reported browser checks. `CW2_AUDIT.md` is the initial historical audit, not the current feature status.

## GitHub

Keep source files, tests, documentation and the public `DATA/raw.csv` in version control. Exclude private account files, databases, backups, secrets, virtual environments and local password-reset utilities. The teaching notebooks do not belong in this repository.
