# CST1510 CW2 — Earthquake data and authentication

This coursework project uses USGS earthquake data, bcrypt authentication and SQLite. The Streamlit application supports account registration, login, a protected earthquake explorer, shared record management, a Dashboard and logout. The explorer includes a table, inclusive minimum-magnitude filtering and selected-earthquake summaries; the Dashboard adds metrics and charts of the stored records.

## Setup and run (Windows PowerShell)

Open this project folder in VS Code. With the existing virtual environment and prepared database, run:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run main.py
```

For a fresh checkout, first install Python 3.12 and create `.venv` with that installation's `python.exe -m venv .venv`, then install the requirements above. Private accounts and databases are deliberately not included in Git.

## Explicit local database setup

The default database is `DATA/app.db`; `CST1510_DB_PATH` can select another path. Login, explorer, management and Dashboard reads use read-only connections. Only submitted registration or management forms open separate, short-lived writable connections in existing-file mode. Connections are closed on success and failure. Startup and ordinary reruns do not import data or create accounts, tables or databases.

For an unprepared checkout, run the loader explicitly:

```powershell
.\.venv\Scripts\python.exe -B load_data.py
```

The loader backs up source data and any existing database under the ignored `DATA/backups/` folder, validates the seven-column CSV and loads it when the records table is absent. Repeated default runs preserve existing records and edits. The optional `--replace-records` flag deliberately replaces all records with the validated CSV after backup; do not use it to launch the application.

Existing valid `DATA/users.txt` accounts are migrated with their original bcrypt hashes; existing database usernames are not replaced. Source CSV/account files remain unchanged. After database setup, use **Create account** beneath the login form to register an ordinary user directly in SQLite, then log in. Confirm the password; it must contain at least eight characters and at most 72 UTF-8 bytes. Registration clears both password fields and does not automatically log you in. The legacy `auth.py` menu still writes file-based accounts, which require an explicit loader run to migrate. The user reported successful browser registration on 6 December 2026; this manual report and automated results are distinguished in `ASSISTANCE_LOG.md`.

## Protected record management

After login, **Explore earthquakes** is the default view. Select **Manage records** to add, edit or delete earthquakes. Logout remains available in all views, including when data loading fails. For this local coursework application, every authenticated account can manage the shared dataset. There are no record ownership or role-based restrictions.

- **Add record:** enter all seven fields. Time accepts a date/time such as `2026-01-01 12:00:00` and is normalized to UTC. Place and magnitude type must contain text; magnitude/depth must be finite numbers, significance a non-negative integer and tsunami either 0 or 1. Explicit submission calls `add_record()` and displays the new database ID. An empty records table still permits adding.
- **Edit one field:** choose an actual database ID and one permitted column outside the edit form. The current value is displayed and the replacement starts with that value. The model validates the replacement text and converts numeric fields. Submission calls `update_record()` once for that field and ID; changing the record or field discards the previous edit draft.
- **Delete record:** review the selected record, tick confirmation for its ID, then submit Delete record. The handler rechecks confirmation and the selected ID before calling `delete_record()`. Confirmation clears on selection changes, successful writes and logout. Leaving management also clears its drafts and confirmation.

IDs come from `get_all_records()`'s `row_id`, including gaps; duplicate places remain separately selectable. They never come from table positions or the seven-field Earthquake export. Every write handler rechecks authentication and uses a fresh `mode=rw` connection to the existing database. The backend retains validation and transaction control. Successful writes refresh the displayed data; zero affected rows report a missing/stale record. Neither ordinary reruns nor opening a view performs a mutation. Management changes only the configured database; source CSV and legacy account files are not rewritten.

Management has automated AppTest coverage. On 6 December 2026, the user reported that the browser add-edit-delete sequence worked for a practice record. This is recorded as user-reported manual verification, separately from automated checks.

## Protected Dashboard

Select **Dashboard** after logging in. It reads the current stored earthquake records through `get_earthquakes()` on every run, including saved management changes. Its charts describe this application's stored dataset. Opening the Dashboard or changing its filter does not fetch API data, import CSVs, migrate accounts or write to the database.

The Dashboard's **Minimum magnitude** input defaults to 2.5, changes in steps of 0.1 and uses the inclusive `Earthquake.meets_magnitude()` comparison. A single analysis table, built from the filtered objects' `to_dict()` results, supplies all three metrics and both charts. Total stored record count is shown separately for context.

- **Earthquakes shown:** number of filtered records.
- **Largest magnitude:** maximum magnitude in that subset.
- **Median depth (km):** median depth in that subset, averaging the middle two depths when the count is even.
- **Magnitude distribution:** counts in occupied one-unit bands such as `2 <= M < 3`, sorted by their numerical lower edge. Lower edges are included and upper edges excluded, so every filtered record appears once, including exact boundaries and the maximum. A single record or identical magnitudes produces one occupied band.
- **Depth versus magnitude:** one point per filtered record, with depth in kilometres on the x-axis and magnitude on the y-axis. Records with identical coordinates remain separate observations, though their plotted points overlap.

Empty datasets and filters with no matches display zero, dashes for unavailable maximum/median values, and no charts. Database/schema/validation failures instead display errors; invalid rows are not silently discarded. The connection closes before calculations and chart rendering. No data or connection is cached in session state.

**Dashboard browser verification remains pending.** Automated tests inspect numerical results and serialized chart data/axes through AppTest; they do not replace the user's visual browser check.

## Week 8

`fetch_data.py` requests up to 500 earthquakes of magnitude 2.5 or greater from the USGS API. It flattens JSON, selects seven columns, converts timestamps, extracts depth and drops invalid rows. It saves `DATA/raw.csv` without a pandas index. Requests use a timeout and handle network/HTTP/JSON failures; a refresh with fewer than 50 usable records preserves the existing CSV. Run this script only when intentionally refreshing the public dataset.

Columns: `time`, `place`, `mag`, `mag_type`, `depth_km`, `significance`, `tsunami`. `mag` and `depth_km` are numeric; `mag_type` is a grouping category. The dataset should contain at least 50 rows after cleaning; the live row count can change.

## Week 9

`auth.py` provides a Register / Log in / Exit menu. Registration checks username validity, case-insensitive duplicates and a minimum password length of eight characters. bcrypt generates a random salt for each hash. Login verifies the supplied password with `checkpw`; hashes are not decrypted. Both registration and login return `(success, message)`.

Legacy accounts persist in `DATA/users.txt`, created on first registration. Only usernames and password hashes are stored. This file is ignored by Git. Unknown usernames and wrong passwords produce the same failure message. The Streamlit application authenticates against the SQLite users table, not directly against this legacy file.

`app_model/` contains database, schema, authentication, session and record helpers. `get_earthquakes(conn)` adapts database records into `Earthquake` objects. `main.py` uses their `meets_magnitude()`, `to_dict()` and `summary()` methods for the explorer. `app_view/manage.py` uses the separate DataFrame/row_id API and existing mutation helpers for management.

## Verification

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
git check-ignore -v DATA/users.txt
```

Tests use temporary files/databases and synthetic accounts; AppTest selects its database through `CST1510_DB_PATH` and restores the environment afterward. They do not use the real account or change the real DATA files. `ASSISTANCE_LOG.md` records actual automated results and distinguishes user-reported browser checks. `CW2_AUDIT.md` is the initial historical audit, not the current feature status.

## GitHub

Keep source files, tests, documentation and the public `DATA/raw.csv` in version control. Exclude private account files, databases, backups, secrets, virtual environments and local password-reset utilities. The teaching notebooks do not belong in this repository.
