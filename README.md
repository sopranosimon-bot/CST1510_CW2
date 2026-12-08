# CST1510 CW2 — Earthquake data and authentication

This coursework project studies USGS catalogue earthquakes in the Turkey–Syria region during February 2023 UTC, with magnitude at least 4.0. The 6 December 2026 import contains 458 earthquakes. It uses bcrypt authentication and SQLite. The Streamlit application supports account registration, login, a protected earthquake explorer, shared record management, a Dashboard and logout. The explorer includes a table, inclusive minimum-magnitude filtering and selected-earthquake summaries; the Dashboard adds metrics and charts of the stored records, including saved edits.

Normal local use starts `main.py`. The separate `cloud_demo.py` entrypoint offers an anonymous, read-only public demo and initializes its own isolated database from the committed public study. See **Community Cloud public demo** below for the live URL and the separate demo setup.

## Setup and run (Windows PowerShell)

Open this project folder in VS Code. With the existing virtual environment and prepared database, run:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run main.py
```

For a fresh checkout, install Python 3.12 and run the following from the checkout root. `py -3.12` selects that installation on Windows; its full `python.exe` path works too. Private accounts and databases are deliberately not included in Git.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
```

Before initializing a separate checkout, clear any inherited database override in that terminal with `Remove-Item Env:\CST1510_DB_PATH -ErrorAction SilentlyContinue`. This affects the current process, not Windows user/machine environment settings. Confirm the default path belongs to this checkout before running the loader:

```powershell
.\.venv\Scripts\python.exe -B -c "from pathlib import Path; from app_model.db import database_path; target = database_path().resolve(); assert target == Path('DATA/app.db').resolve(); print(target)"
.\.venv\Scripts\python.exe -B load_data.py
.\.venv\Scripts\python.exe -m streamlit run main.py
```

The default loader imports the committed CSV without contacting USGS. A missing `DATA/users.txt` is supported: setup creates an empty users table, then **Create account** in the application creates the first account. The study download/replacement commands below are for an explicit new catalogue retrieval, not initial setup from the saved study.

## Explicit local database setup

The default local database is `DATA/app.db`; `CST1510_DB_PATH` can select another path. Login, explorer, management and Dashboard reads use read-only connections. Only submitted registration or management forms open separate, short-lived writable connections in existing-file mode. Connections are closed on success and failure. Normal local `main.py` startup and ordinary reruns do not import data or create accounts, tables or databases.

For an unprepared checkout, run the loader explicitly:

```powershell
.\.venv\Scripts\python.exe -B load_data.py
```

The loader backs up source data and any existing database under the ignored `DATA/backups/` folder, validates the seven-column CSV and loads it when the records table is absent. Repeated default runs preserve existing records and edits. The legacy `--replace-records` flag deliberately replaces database records with the current CSV after backup and still follows the account-migration setup path. To reproduce this study, use the dedicated records-only command below. Neither command launches the application.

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

The Dashboard's **Minimum magnitude** input defaults to 2.5, changes in steps of 0.1 and uses the inclusive `Earthquake.meets_magnitude()` comparison through `EarthquakeAnalysis.filter_magnitude()`. The filtered analysis supplies all three metrics through `statistics()` and exports the same subset through `to_records()` into a table for both charts. Total stored record count is shown separately for context.

- **Earthquakes shown:** number of filtered records.
- **Largest magnitude:** maximum magnitude in that subset.
- **Median depth (km):** median depth in that subset, averaging the middle two depths when the count is even.
- **Magnitude distribution:** counts in occupied one-unit bands such as `2 <= M < 3`, sorted by their numerical lower edge. Lower edges are included and upper edges excluded, so every filtered record appears once, including exact boundaries and the maximum. A single record or identical magnitudes produces one occupied band.
- **Depth versus magnitude:** one point per filtered record, with depth in kilometres on the x-axis and magnitude on the y-axis. Records with identical coordinates remain separate observations, though their plotted points overlap.

Empty datasets and filters with no matches display zero, dashes for unavailable maximum/median values, and no charts. Database/schema/validation failures instead display errors; invalid rows are not silently discarded. The connection closes before calculations and chart rendering. No data or connection is cached in session state.

On 8 December 2026, the user reported that Explorer at **4.0** showed **458** records and a matching selected-event summary; Dashboard at **4.0** showed **458**, maximum magnitude **7.8** and both charts. Both views handled **8.0** without errors or stale results, and returning to **4.0** restored **458**. These are user-reported browser observations, recorded separately from automated AppTest checks in `ASSISTANCE_LOG.md`; the assistant did not observe the browser check.

## Week 8 — Turkey–Syria earthquake study

The project initially used the lecturer's demonstration dataset. The user then selected this regional historical study and adapted the fetch/import workflow with assistance. It is a selected USGS catalogue snapshot, not live data or a complete record of every earthquake that occurred. The regional events are not all classified as aftershocks.

Source and parameter definitions: [USGS FDSN Event API](https://earthquake.usgs.gov/fdsnws/event/1/).

| Study setting | Value |
| --- | --- |
| Format / event type | `geojson` / `earthquake` |
| UTC interval | `2023-02-01T00:00:00Z <= time < 2023-03-01T00:00:00Z` |
| Latitude / longitude rectangle | 35–40°N / 34–41°E |
| Minimum magnitude | 4.0, inclusive |
| Ordering | `time-asc` |

The API uses an inclusive end time; the workflow explicitly excludes any event exactly at March 1. It checks source event IDs, event type, finite coordinates, exact UTC millisecond timestamps, study bounds and all seven existing application fields. Missing or invalid values fail the download; they are not filled or silently discarded. Distinct source IDs remain separate earthquakes even if their seven displayed values match. Study-specific checks are separate from general CRUD validation, so later application edits can fall outside the original study criteria.

The live retrieval at **2026-12-06T10:58:01.960941Z** reconciled **458** events at the count endpoint both before and after downloading, **458** downloaded and unique IDs, **0** end-boundary exclusions, and **458** exported/imported records. Original event timestamps range from **2023-02-03T11:05:09.361Z** to **2023-02-28T23:32:10.728Z**, with magnitudes **4.0–7.8**. The existing application normalizes timestamps to whole UTC seconds: the CSV/database range is **2023-02-03 11:05:09** through **2023-02-28 23:32:10**. The manifest preserves the original millisecond timestamps and coordinates.

`DATA/raw.csv` has exactly these columns in order: `time`, `place`, `mag`, `mag_type`, `depth_km`, `significance`, `tsunami`. Magnitude and depth are floating-point values; significance and tsunami are integers. `DATA/dataset_manifest.json` records the actual query, page requests, study boundaries, UTC retrieval time, source and exported event IDs, validation source fields, reconciled counts, boundary exclusions and CSV SHA-256. Both public files use LF line endings through `.gitattributes` so the checksum survives a Windows checkout.

### Reproduce or stage the study

Stop Streamlit first (Ctrl+C in its terminal). From the project folder, this explicit command downloads a fresh candidate, validates it, backs up the current dataset and installs only the earthquake records:

```powershell
.\.venv\Scripts\python.exe -B load_data.py --study --streamlit-stopped
```

`--streamlit-stopped` is the operator's confirmation; the command does not stop another process. `CST1510_DB_PATH` (or `--database`) selects the existing database. The study command refuses to create one. Catalogue revisions can change later counts; the new manifest records what was actually retrieved.

To download for inspection without touching the live CSV/database:

```powershell
.\.venv\Scripts\python.exe -B fetch_data.py
```

The script prints a new directory under ignored `DATA/candidates/`. After review and stopping Streamlit, install that specific directory:

```powershell
.\.venv\Scripts\python.exe -B load_data.py --study-candidate '.\DATA\candidates\<printed-directory-name>' --streamlit-stopped
```

There is no total-record cap. Requests use pages of at most 20,000 events, the service limit, and compare unique IDs with matching count queries before and after download. Short/malformed pages, duplicate IDs, invalid records or unresolved count changes fail before publication. The retained Week 8 demonstration transformation helpers still have their earlier cleaning behavior; they are not used by the strict study import.

### Backup, publication and recovery

Before replacement, `backup_local_data()` uses SQLite's backup API and verifies integrity, schema and table contents. It also verifies byte-for-byte copies of the previous CSV, legacy account file and manifest when present. Backups stay under ignored `DATA/backups/`. This installation's backup is `DATA/backups/20261206T105847776893Z/`; it contains the previous 500-record database and CSV plus the unchanged legacy account file. No previous manifest existed.

The study installer never calls migration or the internally committing record helpers. It owns one `BEGIN IMMEDIATE` transaction, deletes/inserts only `records`, checks all other tables/schema privately, and publishes the CSV and manifest by individual file renames before committing. Both existing account rows, roles and stored hashes were preserved; `users.txt` was unchanged. Saved management edits thereafter change only the working database, not the imported CSV/manifest.

SQLite and the two public files are separate resources, not one atomic transaction. A durable ignored `DATA/.study-install.json` journal identifies the verified backup before mutation. Ordinary failures roll back and restore the previous database/files. If the process is killed or recovery cannot finish (for example because writes remain blocked), keep Streamlit stopped and repair the underlying issue, then run:

```powershell
.\.venv\Scripts\python.exe -B load_data.py --recover-study --streamlit-stopped
```

Recovery restores the previous dataset using SQLite's backup API and file replacements, then removes the journal. A remaining journal blocks another study installation. It does not prevent someone manually starting Streamlit; do not restart the app until recovery has completed.

## Week 9

`auth.py` provides a Register / Log in / Exit menu. Registration checks username validity, case-insensitive duplicates and a minimum password length of eight characters. bcrypt generates a random salt for each hash. Login verifies the supplied password with `checkpw`; hashes are not decrypted. Both registration and login return `(success, message)`.

Legacy accounts persist in `DATA/users.txt`, created on first registration. Only usernames and password hashes are stored. This file is ignored by Git. Unknown usernames and wrong passwords produce the same failure message. The Streamlit application authenticates against the SQLite users table, not directly against this legacy file.

`app_model/` contains database, schema, authentication, session, record, collection-analysis and isolated demo-startup helpers. `get_earthquakes(conn)` adapts database records into `Earthquake` objects. `main.py` supplies protected reads to `app_view/explore.py`, which uses `EarthquakeAnalysis` for filtering and export, and each selected event's `summary()` for its description. `app_view/manage.py` uses the separate DataFrame/row_id API and existing mutation helpers for management.

## Object-oriented collection analysis

`Earthquake` in `earthquake.py` represents one event and its seven fields. `EarthquakeAnalysis` in `app_model/analysis.py` represents a collection of those objects. Its constructor copies the supplied iterable into its own `earthquakes` list, retaining the original event objects. Adding or removing list entries does not change the caller's collection; the event objects themselves are shared, not deep-copied.

- `filter_magnitude(minimum)` calls each event's `meets_magnitude()` and returns a new analysis. The threshold is inclusive, event order is preserved and the original collection is unchanged.
- `to_records()` calls each event's `to_dict()`, producing fresh dictionaries with exactly the seven earthquake fields. It does not export database IDs.
- `statistics()` returns `count`, `max_magnitude` and `median_depth_km`. It uses Python's standard-library median, including the average of the two middle depths for an even count. Empty collections return `0`, `None` and `None`; the Dashboard displays zero and dashes, while valid zero measurements display as numbers.

`show_dashboard()` in `app_view/dashboard.py` reads fresh objects, closes its database connection, then calls `render_dashboard_data()`, which constructs the analysis. It uses the filtered object's statistics for metrics and records for the existing charts. `show_earthquakes()` in `main.py` passes its protected read to `render_earthquakes()` in `app_view/explore.py`; that renderer constructs and filters the same class for its table, selection and summaries. The public demo reuses these rendering functions with its own public records and never grants a local authenticated session. Database access and validation stay outside the analysis class, which has no database, Streamlit or pandas dependency. Authentication, logout and management's real row IDs keep their existing local paths.

## Verification

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
git check-ignore -v DATA/users.txt
```

Tests use temporary files/databases and synthetic accounts; AppTest selects its database through `CST1510_DB_PATH` and restores the environment afterward. They do not use the real account or change the real DATA files. `ASSISTANCE_LOG.md` records actual automated results and distinguishes user-reported browser checks. `CW2_AUDIT.md` is the initial historical audit, not the current feature status.

On 8 December 2026, collection-analysis integration passed **61 focused tests** in **19.038 seconds**, then the complete suite passed **166 tests** in **50.865 seconds**, with zero failures, errors or skips. All 154 existing tests remain, alongside 11 collection tests and one Dashboard fixture test. The small fixtures check inclusive thresholds, independent collections, seven-field exports, odd/even medians, duplicates, empty results and valid zero measurements. Hash comparisons confirmed all 11 real DATA files were unchanged, including the database, public dataset, private account file, backups and candidate files.

A separate fresh-checkout verification on 8 December tested exact committed revision `e25c9a09596b8c4ce04573e03bf875e1486c4260` in a new virtual environment, with no copied database, private accounts or secrets. Installing the unchanged requirements succeeded and `pip check` reported no broken requirements. The default loader imported **458** records matching the committed CSV/manifest and migrated **0** accounts without `users.txt`.

All **12 automated smoke checks** passed: registration/login and protected access, Explorer/selected summary, Dashboard metrics and both chart payloads, **4.0 → 8.0 → 4.0** in both views, one add/edit/delete cycle restoring the original **458** rows and IDs, and logout. The automated Dashboard median was **10.0 km**. A separate localhost server health/login-page check passed and the server was stopped. The existing complete suite ran **once** in the new environment: **166 passed in 38.562 seconds**, zero failures/errors/skips. All 11 original DATA files remained byte-for-byte unchanged. These results do not constitute a Community Cloud deployment test.

Fresh-checkout versions: **Python 3.12.10**, pip **25.0.1**, Streamlit **1.68.0**, pandas **2.3.3**, requests **2.34.2**, bcrypt **5.1.0**; principal transitive packages were NumPy **2.5.5**, Altair **6.4.0** and PyArrow **26.0.1**. No application, dependency or test correction was needed in that earlier batch. Its final documentation commit was `533a721ae44355e1d208be11d5b77dc807662fec`; the demo changes below were made afterward.

The subsequent demo-readiness change passed **57 focused tests in 17.606 seconds**, then **186 complete-suite tests in 42.879 seconds**, with zero failures, errors or skips. All 166 previous tests remain; 20 new tests cover isolated initialization, concurrent starts, reruns/restarts, missing/corrupt seed data, failed publication, protection of local files, read-only access and public UI restrictions. Tests use disposable fixtures, with one public-snapshot test copying only the committed CSV/manifest into a temporary directory. All 11 real DATA files were unchanged. The current local environment was Python **3.12.10**, Streamlit **1.68.0**, pandas **2.3.3**, requests **2.34.2**, bcrypt **5.0.0**; requirements were not changed.

An automated localhost server check used a temporary copy of public source files and the committed study, with no private database, account file or secrets. Initial startup created 458 records and zero accounts. A later server start preserved the database bytes; Explorer and Dashboard passed **4.0 → 8.0 → 4.0**, selected-event summary, metrics **458 / 7.8 / 10.0 km**, both charts and absence of account/write controls. The console had no traceback/new warning and each verification server was stopped. This was not a browser observation or Community Cloud deployment. Static type checking could not run because the temporary `ty` tool installation failed with package-index connection resets; no dependency was added to the application.

## Community Cloud public demo

**Live demo: [CST1510 Earthquake Explorer](https://cst1510-earthquake-explorer.streamlit.app/).** On 8 December 2026, the user supplied this verified public deployment URL and reported successful live Dashboard checks. This is user-reported manual verification, recorded in `ASSISTANCE_LOG.md`; the assistant did not independently observe those live checks.

**Public demo entrypoint: `cloud_demo.py`, using Python 3.12 and the existing `requirements.txt`.** Community Cloud [runs the selected Streamlit entrypoint from the repository root](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/file-organization). Select this file explicitly for a public demo. No secret, API key, real account, USGS fetch or separate loader command is needed. After the dependency setup above, a local preview uses:

```powershell
.\.venv\Scripts\python.exe -m streamlit run cloud_demo.py
```

The entrypoint itself selects demo mode. There is no browser, session, query-string or environment switch into local mode. `main.py` remains the authenticated local coursework application, with its existing explicit setup and shared CRUD behaviour. It is not the proposed public entrypoint.

`app_model/demo.py` always uses the ignored `.cloud_demo/app.db` inside its project checkout. It ignores `CST1510_DB_PATH`, rejects redirected demo paths and never calls account migration or the local backup/replacement workflow. If and only if that demo file is absent, it validates the committed CSV and manifest with `read_study_candidate()`, uses the existing `create_user_table()` and `load_csv()` on a temporary database, checks the resulting rows and integrity, and publishes the completed file without overwriting an existing target. The users table is empty. Concurrent first visits can prepare separate temporary files but only one complete file is published. Failed builds cannot become the live database; a process killed during a build can leave an ignored temporary file.

Later runs open the demo database read-only. An existing database, including an intentionally empty records table, is never reseeded or reset. A corrupt, unexpected or account-containing file produces an error and is preserved for maintainer investigation. If the demo database disappears, the next visit recreates only the saved public study. Publication uses an exclusive hard link within the demo directory; a filesystem that cannot support this operation fails safely without replacing a database. Windows startup/restart has automated verification; the successful live Dashboard checks above are user-reported. They do not establish durable storage or verify recovery after loss of the cloud filesystem.

### Public access and storage limitations

The local account model lets every registered user alter the shared dataset. It has no record ownership or authorization roles enforced for CRUD, and no application login/registration rate limiting or account verification. Enabling those forms publicly would expose unrestricted shared writes. The public demo therefore has **no registration, login or management controls or callbacks**. Visitors can only explore and filter the public records; forged local session values and URL parameters cannot enable a write path. Local authentication and all local write-handler checks are retained.

The demo prominently warns that its storage is temporary and may disappear on restart, and that any demo accounts or edits would also be temporary. Accounts and edits are disabled in this public version. Community Cloud [does not guarantee persistence of local files](https://docs.streamlit.io/develop/concepts/connections/connecting-to-data); a restart does not necessarily erase them, but Git can recover only the initial public study.

The live application is a **read-only public demonstration**. It is not a durable account/record service or a comprehensive security audit. Public availability and resource-abuse protection have not been load-tested. Durable accounts and edits remain separate work: persistent database storage, recovery/backups, account security and per-user/role authorization with abuse controls are needed before public writes can be enabled. The final stopping checkpoint updates documentation only; the assistant did not rerun deployment, change application code or alter private data.

## GitHub

Keep source files, tests, documentation, public `DATA/raw.csv` and `DATA/dataset_manifest.json` in version control. Exclude private account files, databases, backups, candidates, recovery journals, temporary publication files, secrets, virtual environments and local password-reset utilities. The teaching notebooks do not belong in this repository.
