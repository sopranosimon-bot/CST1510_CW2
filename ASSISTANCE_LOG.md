# Assistance and verification log

This log is chronological. Earlier findings describe the project at that time;
later entries record subsequent changes, checks and remaining work.

Date: 6 December 2026
Scope: focused checking/debugging of the existing Earthquake class and existing tests. This is an assistance record, not an assessed report section.

The audit is a historical snapshot. The partially added database modules and tests from the earlier assistant implementation batch were already present when this batch started. The user reported adding the Earthquake constructor, summary and magnitude comparison during guided work. This batch left earthquake.py unchanged.

No local document defining the coursework's assistive-use policy was found in the inspected materials. This batch followed the user's stated limits: inspect, test, correct a small established defect, and describe the next task. It did not generate missing application features or assessment prose.

Changes made by the assistant in this batch:

| File | Change and reason |
|---|---|
| tests/test_database.py | Imported contextlib.closing and used it for the second read connection in test_csv_and_record_crud_persist. Previously, finally closed the connection before SQLite's connection context manager exited, causing ProgrammingError. The persistence assertions were retained. |
| tests/test_earthquake.py | Added four test methods for constructor attributes, exact summary text, inclusive magnitude comparison, and a correctly typed real CSV record. The magnitude test includes 4.0, 4.2, 5.0 and the immediately adjacent representable floats around 4.2. |
| ASSISTANCE_LOG.md | Recorded the scope, assistance, genuine results and remaining work. |

Commands actually executed from the main project using its Python 3.12.10 virtual environment:

| Command | Result |
|---|---|
| .\.venv\Scripts\python.exe -B -m unittest discover -s tests -v (before changes) | 26 run: 25 passed, 0 assertion failures, 1 error, 0 skipped. Error: test_csv_and_record_crud_persist, sqlite3.ProgrammingError from closing the connection too early. |
| .\.venv\Scripts\python.exe -B -m unittest tests.test_earthquake tests.test_database.DatabaseChecks.test_csv_and_record_crud_persist -v | 5 passed, 0 failures/errors, 0 skipped. |
| .\.venv\Scripts\python.exe -B -m unittest discover -s tests -v (after changes) | 30 passed, 0 failures/errors, 0 skipped. Exit code 0. |
| .\.venv\Scripts\python.exe -B earthquake.py | Printed the established summary and True, True, False for thresholds 4.0, 4.2 and 5.0 with magnitude 4.2. |
| Inline Python through .\.venv\Scripts\python.exe -B - | Read the first CSV row with csv.DictReader, converted its four numeric fields, constructed an Earthquake, and checked its stored values and exact magnitude boundary. Passed; to_dict was confirmed absent. |

The unittest commands were launched through a subprocess wrapper which captured their output and displayed only test outcomes and safe diagnostic information. Before and after each test run, the wrapper compared all existing DATA file contents in memory. They were unchanged; no credentials or digest values were displayed. The first full-suite command genuinely exited 1; the focused and final full-suite commands exited 0.

Verified behavior:

- Constructor stores exactly time, place, mag, mag_type, depth_km, significance and tsunami with their supplied values.
- summary() returned "Magnitude 4.2 earthquake at Practice location" for the practice object.
- meets_magnitude() includes equality and does not round the next higher threshold down.
- The real first record produced "Magnitude 2.93 earthquake at 49 km W of Petrolia, CA".
- csv.DictReader returns strings. The caller converted mag/depth_km to float and significance/tsunami to int. Time, place and mag_type remained strings; tsunami was not converted using bool(string).
- Existing tests passed for legacy/database authentication, safe SQL and record CRUD/persistence, invalid-data handling, CSV preservation, and backup/repeated-migration behavior in temporary databases.
- Constructor dictionary checks inspect vars(quake). They do not verify dictionary export: Earthquake.to_dict() does not exist. The to_dict("records") call in app_model/records.py belongs to pandas, not Earthquake.

No failures remain in the executed checks. Production integration is still missing: before these checks, the only Earthquake construction was the guarded practice block in earthquake.py. The new tests now also construct it. No application module imports or calls it.

The appropriate integration boundary is a new get_earthquakes(conn) function in app_model/records.py wrapping the existing get_all_records(conn). The existing function returns a DataFrame containing row_id plus the seven data columns; keep that public behavior. An object adapter must select the seven data fields and exclude row_id before constructing Earthquake objects.

Next coherent implementation task, proposed only:

- Files: earthquake.py and app_model/records.py, with focused additions to tests/test_earthquake.py.
- Add Earthquake.to_dict() and the get_earthquakes(conn) adapter.
- Inputs: an existing Earthquake object for export; a SQLite connection containing earthquake records for the adapter.
- Expected output: a fresh dictionary with exactly the seven CSV keys and unchanged values/types; a list of Earthquake objects for database reads.
- Acceptance checks: exact keys and values; Earthquake(**quake.to_dict()) preserves the fields; changing an exported dictionary does not change the object; row_id is excluded; empty/missing records return []; numeric types and the inclusive boundary still work; get_all_records still returns its existing DataFrame; database contents remain unchanged; all existing tests stay green.
- This next task was not implemented in this batch.

Not verified here: fresh live API acquisition, migration of real private accounts, a Streamlit interface, AI or deployment. Database/authentication tests used synthetic accounts and disposable files. No application database was created in DATA, no real migration was run, and no source CSV/account contents were changed. Existing uncommitted work was preserved; no commits or pushes were made.

## Object/data adapter follow-up - 6 December 2026

The user explicitly requested this small implementation batch. The assistant
added the two functions below and nine test methods, retaining the existing
tests and assertions. The earlier statements that to_dict and the adapter were
missing are historical; both now exist. This entry records technical assistance,
not an assessed report section.

Files changed in this batch:

| File | Change and reason |
|---|---|
| earthquake.py | Added Earthquake.to_dict(). Each call returns a fresh dictionary containing exactly time, place, mag, mag_type, depth_km, significance and tsunami, using the existing attribute values. Extra attributes such as row_id are not exported. |
| app_model/records.py | Imported Earthquake and added get_earthquakes(conn). It calls get_all_records(conn), selects COLUMNS to exclude row_id, validates each row with the existing validate_record(), and constructs Earthquake objects using seven explicit keyword arguments. |
| tests/test_earthquake.py | Added two export tests and seven adapter tests using disposable SQLite databases. Updated the module description and constructor-test comment to reflect the now-implemented export. Existing tests/assertions were retained. |
| ASSISTANCE_LOG.md | Preserved the earlier batch's record and appended the actual scope, verification and current integration status. |

Validation and API decisions:

- Reused validate_record without changing its existing rules. It produces float
  values for mag/depth_km and int values for significance/tsunami. Numeric text
  is accepted when valid. Missing/non-finite numbers, fractional integer fields,
  negative significance and tsunami values outside 0/1 raise ValueError.
  The adapter supplies no defaults and does not skip invalid rows. The same
  validator also applies its existing date formatting and text trimming.
- get_all_records is unchanged, including its DataFrame columns and row order.
  An empty table and a missing table both produce an empty adapter list, matching
  the reader's established empty-DataFrame behavior. No table is created.
- The adapter does not open, close, commit or roll back connections and does not
  write to the database. It leaves connection and transaction ownership with the
  caller. The connection still works after the read, including after validation
  failure.
- Tests cover exact export keys/values and round-trip construction, independent
  dictionaries, exclusion of row_id, reader delegation/order, numeric types,
  empty/missing tables, unchanged DataFrames and database bytes, read-only
  connections, and a caller's pending transaction remaining uncommitted.
  A deliberately permissive legacy fixture tests valid numeric text and ten
  invalid-value subcases without bypassing validation in production code.

Commands run from the requested main project with its existing virtual environment:

| Command | Actual result |
|---|---|
| .\.venv\Scripts\python.exe -B -m unittest discover -s tests -v (before changes) | 30 passed, 0 failed, 0 errors, 0 skipped; exit 0. |
| .\.venv\Scripts\python.exe -B -m unittest tests.test_earthquake -v | 13 passed, 0 failed, 0 errors, 0 skipped; exit 0. |
| .\.venv\Scripts\python.exe -B -m unittest discover -s tests -v (after changes) | 39 passed, 0 failed, 0 errors, 0 skipped; exit 0. |
| git -c safe.directory='C:/Users/lildr/OneDrive/Desktop/CST1510/Week 08 - Pulling Real Data/CST1510_CW2' --no-optional-locks diff --check | Exit 0; no whitespace errors. Git emitted line-ending notices for earlier changes in .gitignore, auth.py and fetch_data.py. No Git configuration was changed. |

The test commands ran through the same output-filtering subprocess approach as
the previous batch; the wrapper propagated the actual child process exit code.
All existing DATA file contents were compared in memory before and after every
test run and were unchanged. No credential or digest values were printed.
Git still treats the files edited in this batch as untracked from earlier work,
so the ordinary diff check does not include them; added lines were checked
separately for trailing whitespace. A source comparison also confirmed that
get_all_records was unchanged. Tests count methods, not individual subcases.

No failures or unresolved defects were found in this task's executed checks.
A search of project Python files found get_earthquakes calls only in tests.
The adapter now exists in an application module, but no real application caller
uses it yet: the class is not fully integrated into an application workflow.
No UI, live API fetch, real-account migration or assessed report section was
implemented or verified in this batch. Source CSV/private account contents and
unrelated existing work were preserved; no commits or pushes were made.

## Streamlit workflow inspection - 6 December 2026

The user requested integration into one existing read-only Streamlit data view,
with an explicit instruction to report the gap and give the first concrete task
if no interface exists. Inspection was confined to this coursework project's
file inventory, relevant application code, dependencies and assistance record.
No lecturer demo was treated as the coursework application.

Findings:

- No Streamlit entry point, Data/Dashboard pages, pages directory or
  app_model/session.py exists. The complete Python inventory was also checked
  with Git ignore rules disabled, excluding the virtual environment and data.
- auth.py::main is a terminal Register/Log in/Exit menu. It supplies no web
  authentication guard or Streamlit session handling to preserve.
- Streamlit is absent from requirements.txt and from the working Python 3.12.10
  virtual environment, as checked with importlib.metadata.
- The default DATA/app.db file is also absent. No database was created or
  imported. app_model/db.py supports the CST1510_DB_PATH override for later tests.
- get_earthquakes remains defined in app_model/records.py and called only by
  tests. Application integration is incomplete.

Only ASSISTANCE_LOG.md changed in this batch. No page/function/import code,
dependencies or existing tests were changed, and no packages were installed.

Actual checks:

| Check/command | Result |
|---|---|
| .\.venv\Scripts\python.exe -B -m unittest discover -s tests -v | 39 passed, 0 failed, 0 errors, 0 skipped; exit 0. |
| git -c safe.directory='C:/Users/lildr/OneDrive/Desktop/CST1510/Week 08 - Pulling Real Data/CST1510_CW2' --no-optional-locks diff --check | Exit 0. Existing line-ending notices concerned .gitignore, auth.py and fetch_data.py. No Git configuration was changed. |
| Streamlit AppTest and application launch | Not run: neither a Streamlit interface nor the Streamlit package exists here. |

The suite was run through an output-filtering subprocess wrapper that propagated
its exit code. All existing DATA file contents were compared in memory before
and after the run and were unchanged; no private values or digests were printed.
The log is untracked from earlier work, so its new lines were also checked
separately for trailing whitespace. No commits or pushes were made.

The existing class/adapter tests still verify model-level magnitude boundaries,
empty results and database preservation. They do not verify a web authentication
guard, logged-in UI access, UI filtering/empty messages, selection state or the
selected record's displayed summary. Those requested interface checks remain
unperformed; they are not counted as skipped unittest cases.

First concrete implementation task, proposed only: create a minimal Streamlit
login/logout shell before adding the earthquake data view.

- Files: main.py, app_model/session.py, requirements.txt and a focused unittest
  module for Streamlit AppTest. Add a compatible Streamlit dependency as part of
  that task; none was installed or selected during this inspection.
- Inputs: a pre-created database selected through database_path()/CST1510_DB_PATH,
  synthetic credentials in tests, and the existing
  app_model.users.login_user(conn, username, password) returning (ok, message).
- Output: a login form while logged out, a protected placeholder after successful
  login, and a logout action that clears authenticated state. Check the session
  guard before rendering protected content. Do not persist credentials in the
  session or display them.
- Keep the shell's database reads on a caller-owned connection, close it after
  use, and show a setup message for a missing/unprepared database. Do not create,
  migrate or import data during Streamlit reruns.
- Acceptance: AppTest with a temporary database verifies logged-out blocking,
  rejected credentials, successful login, session persistence across reruns and
  logout. Database contents remain unchanged and all existing tests pass.

After that prerequisite, the intended data-view flow is: authentication guard,
get_earthquakes(conn), meets_magnitude(threshold), a table prepared with to_dict(),
and summary() for an object selected from those same filtered results. The page
must report empty/no-match results and validation errors. Existing DataFrame and
row_id APIs must remain available for future management forms. This flow has not
been implemented or verified.

There is no runnable Streamlit launch command for the current files. Once the
proposed main.py and dependency exist, the intended command from this project is:

```powershell
.\.venv\Scripts\python.exe -m streamlit run main.py
```

That is a future command, not a successful launch performed in this batch.

## Environment and database setup - 6 December 2026

The user explicitly authorized installing Streamlit and initializing the absent
database, while leaving interface implementation for the next guided task.
Earlier entries reporting an absent dependency/database are historical.

Dependency work:

- Added streamlit>=1.68,<2 to requirements.txt. The three existing requirements
  were preserved. Installed Streamlit 1.68.0 into this project's existing Python
  3.12.10 virtual environment, together with 22 required dependency packages.
- All 38 pre-existing package versions were held fixed using a temporary pip
  constraints file and verified unchanged afterward. No pip upgrade was made.
  The temporary constraints additionally fixed Streamlit to the resolved 1.68.0.
- The first dependency dry run failed with a package-server connection reset.
  It changed no packages. A retry succeeded; the subsequent installation exited
  0. There are no outstanding dependency conflicts. pip check passed both before
  and after installation with "No broken requirements found."
- Both import streamlit and from streamlit.testing.v1 import AppTest succeeded.
  This verifies availability only; no application or AppTest UI scenario was run.
- Consulted the official [Streamlit package page](https://pypi.org/project/streamlit/)
  and [AppTest reference](https://docs.streamlit.io/develop/api-reference/app-testing/st.testing.v1.apptest).
  The installed version was verified locally, not inferred from documentation.

The actual installation used the following pip arguments via a subprocess
wrapper; <temporary constraints file> was generated from the installed versions
and removed automatically afterward:

```text
.\.venv\Scripts\python.exe -m pip install -r requirements.txt --constraint <temporary constraints file> --upgrade-strategy only-if-needed --disable-pip-version-check --no-input --progress-bar off --retries 2 --timeout 30
```

Database preparation and results:

- Read app_model/db.py, schema.py, records.py, users.py and load_data.py before
  any real database connection. Resolved database_path().resolve() to
  C:\Users\lildr\OneDrive\Desktop\CST1510\Week 08 - Pulling Real Data\CST1510_CW2\DATA\app.db.
  The file was absent. The initialization wrapper checked absence again before
  allowing the loader to run; it would have stopped if a database had appeared.
- Validated the CSV header and every row with the existing COLUMNS and
  validate_record implementation before import: 500 rows, 0 invalid rows.
- Inspected the loader's replacement behavior: load_csv explicitly replaces
  records, but run_migration with replace_records=False skips an existing records
  table. No replacement flag was used. The loader creates backups before its
  database operations and migrates only users whose names do not already exist.
- The existing source account parser found 1 valid unique account, 0 duplicate
  valid account rows, 0 invalid nonblank rows and 0 blank lines. There were 0
  users in a pre-existing application database because the database was absent.
- Ran run_migration once against the real target. It created the users/records
  tables, loaded 500 records and migrated 1 user. Final counts: 500 records,
  1 total user. No account was registered or reset in this batch.
- Verified both table schemas and SQLite integrity through a read-only
  connection. All stored records matched the validated CSV, including when read
  through get_earthquakes. Compared migrated credential strings internally to
  confirm exact preservation; no usernames, passwords or stored hashes appeared
  in output.
- Backup created at DATA/backups/20261206T064350881882Z/. Both source-file copies
  were checked byte-for-byte. Original DATA/raw.csv and DATA/users.txt remained
  unchanged. There was no existing database to back up.

The following existing function was called from inline Python, run using
.\.venv\Scripts\python.exe -u -B - from this project, after the preflight checks:

```python
from pathlib import Path
from app_model.db import database_path
from load_data import run_migration

run_migration(
    data_folder=Path("DATA").resolve(),
    db_path=database_path().resolve(),
    replace_records=False,
)
```

This is explicit setup, not startup behavior. No import-time initialization or
Streamlit rerun hook was added. Future UI code must not call the loader on each
run. The existing synthetic migration tests cover repeat runs without duplicate
accounts or replacement of record edits; the real loader was not run twice.

Existing function contracts relevant to the next task (unchanged):

| Function | Return and failure behavior | Connection ownership |
|---|---|---|
| database_path(path=None) | Returns a Path. An explicit argument takes precedence over CST1510_DB_PATH, then the default project DATA/app.db. It does not open the database. | No connection. |
| connect_database(path=None) | Returns sqlite3.Connection; creates parent directories/database if needed. The special path ":memory:" opens an in-memory database. Filesystem/SQLite opening errors propagate. | The caller must close it. A connection context manager commits/rolls back but does not close; use contextlib.closing or an explicit close. |
| register_user(conn, username, password) | Returns (True, "Registered. You can log in now.") on success, or (False, message) for input-validation failure or a case-insensitive duplicate username. Passwords must have at least 8 characters and at most 72 UTF-8 bytes. Successful registration hashes with bcrypt and commits the insertion; it requires a writable connection. Other SQLite operational errors propagate. | Uses the supplied connection and leaves it open. |
| login_user(conn, username, password) | Returns (True, "Welcome back!") on success. Invalid/unknown credentials, oversized input or a malformed stored hash return (False, "Wrong username or password."). Missing-table/other SQLite operational errors propagate. No session is created by this function. | Read-only operation on the supplied connection; leaves it open. |
| run_migration(data_folder=DATA_FOLDER, db_path=None, replace_records=False) | Returns a dictionary with backup, records_loaded, records and users_added. In this setup records_loaded=500, records=500 and users_added=1. Backup/CSV/database exceptions propagate to a direct caller; the existing CLI reports a generic failure and exits 1. | Opens and closes its own connection using contextlib.closing. |

Verification performed after installation and database setup:

| Check | Actual result |
|---|---|
| .\.venv\Scripts\python.exe -B -m unittest discover -s tests -v | Run once after setup: 39 passed, 0 failed, 0 errors, 0 skipped; exit 0. |
| .\.venv\Scripts\python.exe -m pip check --disable-pip-version-check | Exit 0; no broken requirements. |
| git -c safe.directory='C:/Users/lildr/OneDrive/Desktop/CST1510/Week 08 - Pulling Real Data/CST1510_CW2' --no-optional-locks diff --check | Exit 0; no whitespace errors. Git emitted line-ending notices, including for requirements.txt. |
| git check-ignore / git ls-files checks | Application database, account file, actual backup files, virtual environment and secret paths are ignored and untracked. Existing .gitignore rules were sufficient and were not changed. |

The unittest command ran through an output-filtering wrapper that propagated
the child exit code. All DATA file contents, including the newly initialized
database and backups, were unchanged by the test run. The untracked log's new
lines were also checked separately for trailing whitespace.

Reviewable file changes in this batch: requirements.txt and ASSISTANCE_LOG.md.
Ignored local changes: installed packages in .venv, new DATA/app.db and the
timestamped backup folder. Existing model code, tests, source data and unrelated
work were preserved. No commits or pushes were made.

No setup blocker remains. main.py, the Streamlit login/session interface and
protected pages remain unimplemented for the next guided task. No real-account
interactive login was attempted; authentication tests used synthetic accounts.

## Minimal Streamlit login/session interface - 6 December 2026

The user authorized only login, a protected home section, logout and their
tests. The assistant read the existing database/authentication implementations
and added the following files; the existing 39 tests and model implementations
were retained without changes.

| File | Assistance provided |
|---|---|
| main.py | Added the real Streamlit entry point, requested title, username/password form, submit callback calling the existing login_user, protected welcome section and logout callback. |
| app_model/session.py | Added init_session() and require_login(). Defaults are set only when absent; unauthenticated access stops before protected content. |
| tests/test_streamlit_login.py | Added 14 unittest/AppTest methods using temporary databases, synthetic credentials and a restored CST1510_DB_PATH override. |
| ASSISTANCE_LOG.md | Recorded implementation decisions, actual test attempts, corrections, final results and limits. |

How the implementation works:

- main() displays "CST1510 Earthquake Explorer" and initializes the two custom
  authentication fields: authenticated and username. These belong to the current
  Streamlit session, not a module-level dictionary or shared cache.
- The logged-out form uses a password-type text input and clear_on_submit=True.
  Its submit_login() callback reads the newly submitted widget values, immediately
  clears the password widget, resets authentication/identity, and rejects empty
  credentials. Authentication is performed only on form submission.
- The callback resolves database_path(), respecting CST1510_DB_PATH, and checks
  is_file() before opening a connection. SQLite mode=ro prevents file creation
  even if the database disappears after that check. This deliberately uses a
  read-only SQLite connection instead of the existing helper that can create a
  missing database; database_path() and login_user() are reused unchanged.
- contextlib.closing closes the connection after successful/rejected login and
  after a database query error. The existing login_user returns (ok, message).
  Only ok is True sets authenticated and the stripped username. SQLite/OSError
  failures produce a fixed helpful message, without raw exceptions or credentials.
- require_login() runs before the welcome text, "You are logged in." and logout
  button. Ordinary reruns preserve authenticated state. logout() resets the login
  flag, clears identity and removes old form inputs.
- Both button callbacks run before Streamlit's automatic page rerun, so successful
  login reaches the protected section and logout returns to the form without an
  extra explicit st.rerun(). The password exists only transiently in its input
  and callback-local variable; no password, hash or connection is placed in custom
  authentication state. Error feedback is rendered directly, not saved there.
- No migration, CSV import, table setup, account creation or database write is
  part of app startup, imports, login, logout or reruns. Registration and data
  tables/charts/CRUD were not added.

The callback design was checked against the official
[form processing guide](https://docs.streamlit.io/develop/concepts/architecture/forms)
and [form API](https://docs.streamlit.io/develop/api-reference/execution-flow/st.form).
The installed Streamlit version is 1.68.0; its local API signatures and actual
AppTest execution were also checked.

Test coverage:

- Fresh sessions and a direct script using require_login cannot render protected
  content; the password input uses password mode.
- Unsubmitted form input does not authenticate. Wrong/unknown and empty
  credentials remain logged out. Successful authentication uses the real bcrypt
  login implementation and reaches the expected welcome section.
- Authentication persists across ordinary reruns; logout clears access, identity
  and old inputs. Independent AppTest sessions do not share authentication.
- A missing database shows a message without creating a file or parent directory.
  A simulated SQLite connection failure and a real missing-users-table query
  failure leave the user logged out and clear the password.
- Captured real SQLite connections reject further queries after success,
  credential rejection or query failure, demonstrating that they were closed.
- Login, reruns, logout and rejected login leave the temporary database bytes
  unchanged, including its record rows and stored account data. No extra files
  appear in that temporary data folder.
- New tests use only synthetic accounts in temporary databases, restore the
  environment after each test, and never authenticate with the real account.
  Authentication is not mocked into succeeding: spies delegate to login_user;
  only infrastructure errors are injected in their dedicated failure test.

Actual test attempts and corrections:

| Command/check | Result |
|---|---|
| .\.venv\Scripts\python.exe -B -m unittest tests.test_streamlit_login -v (first draft) | 14 methods run: 6 passed, 1 failed, 7 had errors, 0 skipped. unittest reported 11 error entries because some methods contained multiple failing subtests. Exit 1. |
| Inline diagnostic of the two affected test patterns | 2 methods run: 1 failure and 1 error; used to inspect the test API mistakes, not a passing verification. |
| .\.venv\Scripts\python.exe -B -m unittest tests.test_streamlit_login -v (after corrections) | 14 passed, 0 failed, 0 errors, 0 skipped; exit 0. |
| .\.venv\Scripts\python.exe -B -m unittest discover -s tests -v | 53 passed, 0 failed, 0 errors, 0 skipped; exit 0. Includes all 39 existing tests. |
| git -c safe.directory='C:/Users/lildr/OneDrive/Desktop/CST1510/Week 08 - Pulling Real Data/CST1510_CW2' --no-optional-locks diff --check | Exit 0. Existing line-ending notices were informational. |
| In-memory Python compilation and added-file whitespace checks | Passed for all three new Python files. The untracked files/log were checked separately because ordinary git diff omits them. |

The draft tests incorrectly accessed AppTest's public session object through
filtered_state; Streamlit 1.68 exposes to_dict() instead. They also attempted to
submit staged form values after a separate unsubmitted AppTest.run(), which had
discarded those staged edits. The tests now use to_dict() and enter credentials
again when checking explicit submission. All intended assertions were retained;
the production implementation needed no changes after these test corrections.

Counting correction: the first output-filtering wrapper printed 2 passed by
subtracting 11 subtest error entries and 1 failure from 14 methods. That was not
the number of passing methods. The table above correctly counts 6 passed methods,
1 failed method and 7 errored methods; subsequent wrapper summaries count unique
method IDs. The raw unittest failure/error results were not hidden or treated as
a pass.

The test commands ran through output-filtering subprocess wrappers that
propagated their actual exit codes. Before/after byte comparisons found all real
DATA files, including the application database, CSV, private account file and
backups, unchanged. No password or stored hash values were printed. Streamlit
emitted its bare-mode "missing ScriptRunContext" warning while AppTest was used;
the final tests passed with no uncaught application exceptions.

The application can now be launched from this project with:

```powershell
.\.venv\Scripts\python.exe -m streamlit run main.py
```

This batch verified the actual entry-point script through AppTest; it did not
launch a browser/server or attempt an interactive login with the real account.
There are no remaining failures in the executed checks. Registration, earthquake
views and charts/CRUD remain for later tasks, and get_earthquakes is still not
called by this login-only application. No commits or pushes were made.

## Protected Earthquake model integration - 6 December 2026

The user authorized one protected, read-only earthquake view. The assistant
extended main.py, added tests/test_streamlit_earthquakes.py and updated this log.
The existing Earthquake class, database/validation/authentication modules,
session guard, dependencies and all 53 existing tests/assertions were preserved.
Earlier entries saying that no application calls get_earthquakes are historical:
main.py::show_earthquakes now calls it in the real protected application.

Implementation and method use:

- require_login() executes before earthquake loading or display. Welcome text
  and the logout button are rendered before the data view, so data errors cannot
  remove the logout action.
- open_read_only_database() resolves database_path(), checks that the file
  exists and opens its URI with mode=ro. main() owns the current run's connection
  through ExitStack and contextlib.closing, including when guards stop execution
  or loading fails. No connection or object list is put in session state/cache.
- To retain the existing one-connection-per-login behavior, the keyed submit
  trigger is now handled before rendering the form, rather than in a login
  callback. submit_login(connections) still calls the existing login_user only
  on submission and clears the password before creating widgets. Successful
  authentication and the first earthquake read share that run's connection.
  Later authenticated reruns open a fresh read-only connection. Logout remains
  a callback. All 14 existing login tests passed without changes.
- show_earthquakes() calls get_earthquakes(conn) to obtain validated objects.
  A missing records table receives a setup error in the UI; the existing
  DataFrame/adapter behavior for a missing table was not changed.
- "Minimum magnitude" is an unbounded number input with value=2.5 and step=0.1.
  The filtered list calls each object's meets_magnitude(threshold), retaining
  the existing inclusive comparison. Counts are the filtered/total list lengths.
- The displayed DataFrame is built from quake.to_dict() for each filtered
  object, using the existing COLUMNS order: time, place, mag, mag_type, depth_km,
  significance, tsunami. st.dataframe(..., hide_index=True) preserves numeric
  values and excludes database row_id metadata. Backend management APIs remain
  unchanged.
- The selector's underlying options are integer positions in the current
  filtered list. Labels contain a one-based position, time and place, so repeated
  place names remain distinct. It deliberately has no fixed key: changed option
  labels reset it to a current option. Its return value indexes the current list,
  and that object's summary() is displayed. No previous object/summary is saved.
- Filter and selector values use Streamlit's widget-managed state, leaving only
  authenticated and username as custom authentication state. Empty data and no
  matches show counts and separate explanatory messages, with no selector or old
  summary. Missing/unreadable databases, invalid rows and missing schema show
  errors instead of being reported as legitimate empty data.
- No CSV import, migration, table creation/reset, account creation, data writes,
  registration, CRUD or charts were added to application startup or reruns.

Checked the installed Streamlit 1.68.0 signatures and the official
[widget behavior guide](https://docs.streamlit.io/develop/concepts/architecture/widget-behavior),
[selectbox API](https://docs.streamlit.io/develop/api-reference/widgets/st.selectbox)
and [DataFrame API](https://docs.streamlit.io/develop/api-reference/data/st.dataframe).
Small isolated AppTest probes verified that unnamed widgets add no public custom
state keys, a changed selector option set resets an out-of-range position, and
hide_index=True is present in the rendered table configuration.

The 19 new unittest/AppTest methods use synthetic accounts and temporary
databases selected through CST1510_DB_PATH, restoring the environment after each
test. Normal flows use the real adapter and class methods. Coverage includes:

- Logged-out access cannot call the earthquake reader or display its controls;
  logout blocks further queries and removes data/selection/summary output.
- Successful login shows the expected seven-column numeric table, hidden pandas
  index, float default/step and accurate "Showing X of Y earthquakes" counts.
- Exact magnitude equality includes the record, lower magnitudes are excluded,
  and thresholds below/above the dataset range are accepted.
- Selecting different rows produces their corresponding summaries. Filtering
  cannot leave a position outside the new result list or a removed row's summary.
  Duplicate place labels are separately selectable by position/time.
- Empty tables, no matches, a single record and identical magnitudes all work.
  Returning from no matches rebuilds a valid selector and current summary.
- Missing files do not create a file or parent directory. A corrupt SQLite
  fixture, fractional significance, missing records table and incomplete schema
  produce clear loading/validation errors while preserving home/logout.
- A SQLite authorizer denying record reads exercises the real pandas-wrapped
  database error path. Read-only enforcement rejects attempted writes in the
  disposable fixture. Connections are closed on normal reads and query failure,
  and application actions preserve all temporary database bytes and account data.

Actual verification, using the project's existing virtual environment:

| Command/check | Result |
|---|---|
| .\.venv\Scripts\python.exe -B -m unittest tests.test_streamlit_login -v | 14 passed, 0 failed, 0 errors, 0 skipped; exit 0, after the main.py adaptation. |
| .\.venv\Scripts\python.exe -B -m unittest tests.test_streamlit_earthquakes -v (first draft) | 19 methods run: 17 passed, 0 failed assertions, 2 errored methods, 0 skipped. unittest reported 4 error entries from connection cleanup; exit 1. |
| .\.venv\Scripts\python.exe -B -m unittest tests.test_streamlit_earthquakes -v (after test correction) | 19 passed, 0 failed, 0 errors, 0 skipped; exit 0. |
| .\.venv\Scripts\python.exe -B -m unittest discover -s tests -v | 72 passed, 0 failed, 0 errors, 0 skipped; exit 0. Includes all 53 existing tests. |
| git -c safe.directory='C:/Users/lildr/OneDrive/Desktop/CST1510/Week 08 - Pulling Real Data/CST1510_CW2' --no-optional-locks diff --check | Exit 0; no whitespace errors. Existing line-ending notices were informational. |
| In-memory compilation and whitespace checks for main.py and the new test file | Passed. Untracked additions/log lines were checked separately because ordinary git diff omits them. |

The first new test run exposed a test-only thread issue: AppTest opens SQLite
connections in its script thread, while unittest inspections/cleanup run in the
test thread. The two connection-tracking fixtures now set check_same_thread=False
only on their temporary connections. Their closed-connection assertions therefore
test actual closure rather than SQLite's thread restriction, and cleanup can run
safely. Production SQLite settings and the intended assertions were unchanged.

The unittest commands ran through output-filtering subprocess wrappers that
propagated real exit codes and counted unique methods separately from repeated
error entries. Before/after byte comparisons showed every real DATA file,
including the application database, CSV, private accounts and backups, unchanged.
No private account values or stored hashes were displayed. Streamlit emitted its
existing bare-mode ScriptRunContext warnings during AppTest; final checks had no
uncaught application exceptions.

The real application caller and its model integration are now implemented and
verified through AppTest. No browser/server session or real-account interactive
login was attempted in this batch. No failing checks remain. Registration, CRUD
and charts remain for later tasks. No commits or pushes were made.

## Local application checkpoint - 6 December 2026

The user requested one local commit named `Add authenticated earthquake explorer`.
The assistant inspected the actual repository under
`Week 08 - Pulling Real Data/CST1510_CW2`, its `main` branch, configured `origin`,
history and staged/unstaged changes. The index was initially empty. The selected
checkpoint includes the existing application, its complete local backend/model
dependencies, explicit migration/fetch/legacy-authentication scripts, requirements,
ignore rules, tests and supporting documentation. The public CSV and original
test file were already tracked and unchanged. No application behavior was changed
for this checkpoint. README setup/launch instructions were brought up to date;
one pre-existing trailing-space line in this log and a surplus blank line at the
end of the historical audit were cleaned up.

User-reported manual browser verification (reported by the user, not repeated or
independently observed by the assistant in this batch):

- Login worked.
- Setting minimum magnitude to 4.0 filtered earthquakes successfully.
- Selecting different earthquakes displayed their matching summaries.
- Logout hid protected content.
- Logging in again restored access.

Registration was checked separately by inspecting the entry point and existing
authentication code/tests. `main.py` has login/logout and a protected read-only
view, but no registration interface. `app_model.users.register_user(conn,
username, password)` provides database registration; the legacy `auth.py` menu
provides file-based registration. Those paths have automated temporary-fixture
tests. Successful browser login is not evidence of browser registration, and the
user did not report registering through the browser.

The existing CRUD contracts were also reviewed without changing them:
`add_record(conn, values)` validates all seven fields and returns a new SQLite
rowid; `update_record(conn, row_id, column, value)` and
`delete_record(conn, row_id)` return the affected-row count (normally 1, or 0 for
a missing record/table). Update validates an allowlisted field. Updates/deletions
require the database `row_id` exposed by `get_all_records`, not a selector position
or the seven-field Earthquake export. The helpers manage transactions but leave
connection closure to callers. Validation/SQL errors propagate. These record
helpers enforce no user role or ownership restrictions; the records schema has
no owner field. The current web application has no management forms and opens
only read-only connections.

Private account files, the live database, backups, virtual environment and
secrets were excluded from the reviewed file list; the existing ignore rules
were checked. No temporary password-reset utility exists in this checkout and
none is included. Candidate text was scanned for stored bcrypt values, private
keys and common access-token patterns without printing any matching contents;
no matches were found. No account reset or real-data migration was performed.

Fresh automated verification for this checkpoint:

- `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v` ran once:
  **72 passed, 0 failed, 0 errors, 0 skipped** in 18.616 seconds; exit 0.
  This includes the database/legacy registration tests, 14 login/session AppTest
  methods and 19 earthquake-view AppTest methods. No assertions were changed.
- The command ran in an output-filtering subprocess wrapper that preserved its
  actual exit code. All candidate file bytes were identical before/after the run,
  and every real DATA file was byte-for-byte unchanged. Only documentation was
  subsequently updated to record these results. AppTest emitted its existing
  bare-mode ScriptRunContext warnings; no application exceptions remained.
- `git diff --check` passed. New files are also checked in the staged checkpoint
  below, because an unstaged diff alone does not include untracked files.

Neither Git identity field was configured. As explicitly authorized by the user,
the repository-local identity was set to Simon Sokolowski and
244851221+sopranosimon-bot@users.noreply.github.com; global Git configuration was
not changed. Git's ownership safeguard required a per-command safe.directory
override for this exact project, without changing the global trusted-directory
list. The configured origin is
`https://github.com/sopranosimon-bot/CST1510_CW2.git` for fetch and push; no remote
network operation was performed.

The first staged whitespace check found the historical audit's surplus blank
line at EOF. Only that formatting was corrected; its historical findings were
preserved. No source-code or test changes were needed after the successful run.

After that correction, both `git diff --check` and `git diff --cached --check`
passed, including all newly added files. The 26 explicitly reviewed paths produce
24 changed files; the public CSV and original test remain unchanged. Staged text
matches the reviewed working files apart from Git's line-ending normalization.
The staged credential-pattern scan and full candidate whitespace scan found no
issues. There are no unrelated staged files, and no private data or reset utility
is tracked. This checkpoint records preparation and verification only; it does
not claim new browser checks, registration UI, CRUD UI or charts. No push is part
of this task.

## Streamlit account registration - 6 December 2026

The user authorized a bounded registration interface and a local commit after
verification, starting from checkpoint
`0543deb2636ee6e7f7226d27f971823d81aafc1e`. The working tree and index were clean
at the start. The assistant changed `main.py`, added
`tests/test_streamlit_registration.py`, adjusted one button-list expectation in
each existing Streamlit test module, and updated README and this assistance log.
No backend, dependency, session-guard or Earthquake implementation was changed.

The logged-out page now has a Create account section below the existing login
form. Its separate form uses register_username, register_password,
register_confirm_password and register_submit keys. Both password fields are
masked. The displayed requirements match the existing validator: at least eight
characters and at most 72 UTF-8 bytes. All login widget keys are unchanged.

Only the registration submit button invokes `submit_registration()`. Its callback
reads the submitted widget values and immediately clears both password fields
before widgets are rebuilt; the form also uses clear_on_submit=True. The handler
checks confirmation, resolves `database_path()` and requires an existing file.
It opens a separate SQLite URI connection with mode=rw, uri=True and timeout=10,
retaining the model's default transaction and tuple-row configuration. The
connection is enclosed in contextlib.closing, including validation and SQL failure
paths. It is never stored in session state or a cache.

The callback delegates registration to the existing
`app_model.users.register_user(conn, username, password)`. Validation,
case-insensitive duplicate rejection, bcrypt hashing, ordinary-user role and
commit/rollback behavior remain in the model. Its (ok, message) result is shown
as success or error; success invites login and does not authenticate the user.
Missing/unavailable database messages do not expose raw diagnostics. No schema
initialization, migration, CSV import or account creation occurs on startup or
ordinary reruns. Login and earthquake queries retain mode=ro connections.

The assistant checked the installed Streamlit 1.68.0 form/submit signatures and
the official [forms guide](https://docs.streamlit.io/develop/concepts/architecture/forms)
for submission callbacks and current widget values. The callback obtains values
from keyed widget state, rather than retaining passwords in callback arguments
or other custom state.

The 13 new unittest/AppTest methods use synthetic credentials and temporary
databases selected through CST1510_DB_PATH; cleanup restores the environment.
Normal registration and login use the real model implementations. Coverage:

- Logged-out form order, distinct keys, masked fields and actual requirements.
- No database access or registration from startup or an unsubmitted form.
- Successful registration, bcrypt verification, role=user, committed persistence
  and subsequent real login into the protected earthquake view.
- Confirmation mismatch before database access; invalid/empty usernames and
  passwords; exact eight-character and 72-byte boundaries; overlong Unicode.
- Exact, case-insensitive and whitespace-normalized duplicate usernames.
- Clearing both password fields on success and all tested rejection/failure
  paths, with no submitted password retained after login.
- Ordinary reruns after success do not create accounts or reopen the database.
- Missing files/directories are not created; connection/permission failures,
  corrupt files, missing tables and denied SQL writes yield safe errors.
- Registration connections close on success, validation rejection, duplicates
  and SQL failure. Test-only connections disable same-thread checking so closure
  assertions verify a closed connection rather than a thread-access error.
- Existing fixture account identities/hashes/roles and earthquake records are
  preserved; rejected writes and subsequent read-only login preserve file bytes.

All existing test methods and coverage were retained. The only changes to old
tests were two exact button-list expectations: a logged-out page now correctly
contains both Log in and Create account. No assertion was removed or weakened.
README now describes browser registration and its limited writable connection.

Actual verification with the existing virtual environment:

| Command/check | Result |
|---|---|
| .\.venv\Scripts\python.exe -B -m unittest tests.test_streamlit_registration -v | 13 passed, 0 failed, 0 errors, 0 skipped; 5.750 seconds, exit 0. |
| .\.venv\Scripts\python.exe -B -m unittest discover -s tests -v | Run once after implementation: 85 passed, 0 failed, 0 errors, 0 skipped; 21.548 seconds, exit 0. Includes all 72 prior tests. |
| New test-file review | In-memory compilation, whitespace and credential-pattern checks passed; existing test method names were retained. |

Test commands ran through output-filtering subprocess wrappers that propagated
their actual exit codes. Every real DATA file was byte-for-byte unchanged before
and after both runs; source/test files also remained unchanged during the full
run. No real account was created or used. No passwords or stored hashes were
printed. AppTest emitted its existing bare-mode ScriptRunContext warnings; there
were no test failures or uncaught application exceptions. Only documentation was
updated after the successful full run.

Browser registration is implemented and verified through AppTest, but remains
**awaiting the user's manual browser check**. The earlier user-reported login,
filter, selection and logout checks did not verify this new registration form.
No interactive real-account registration was attempted by the assistant. Charts
and record-management forms remain outside this task; no push is authorized.

Final review: `git diff --check` and `git diff --cached --check` both passed,
including the new registration test file. The six explicitly selected files
matched their staged content after line-ending normalization; credential-pattern
and whitespace scans found no issues. No private DATA files, backups, environment
files or reset utility were selected. The existing configured Git identity is
used for the requested local commit, `Add account registration to Streamlit`;
the prior checkpoint remains its parent and unrelated work is preserved.

## Protected earthquake record management - 6 December 2026

Starting checkpoint: `7c544865d3d7d0a8d6b09f45f6575e7e182856fc`. The working tree
and index were clean. The user reported that **registration worked in the
browser**. This is user-reported manual verification, not a browser check repeated
or independently observed by the assistant. It supersedes the earlier pending
registration note. Manual create/update/delete verification remains pending.

The assistant read the existing database, records, schema, authentication/session
and interface code before implementing this bounded feature. New files are
`app_view/__init__.py`, `app_view/manage.py` and
`tests/test_streamlit_management.py`. main.py now offers a protected View radio:
Explore earthquakes is the default and preserves the existing Earthquake-based
workflow; Manage records calls the new view. Welcome/logout remain above either
view, including data-loading errors. Logout clears management state and restores
the default view for subsequent login. README documents the current behavior.

Access rule, as explicitly requested: all authenticated accounts manage the same
shared dataset. No role or ownership system was added. require_login() executes
before management data is loaded or shown and again at the start of each write
handler and the common write helper. Backend SQL, validation, transaction behavior
and connection configuration are unchanged.

Form behavior:

- Add uses inputs for all seven fields: time/place/magnitude type as text,
  magnitude/depth as floats, significance as a non-negative integer and tsunami
  as 0 or 1. Only its submit callback calls add_record(), displaying the returned
  ID on success. An existing empty records table retains the add form.
- Management reads get_all_records() through a short-lived read-only connection.
  The selector options are actual integer row_id values; labels contain ID, time
  and place. A selected-record table is shown. No identifier is derived from a
  list position, DataFrame index or Earthquake.to_dict().
- Record and field selectors are outside the edit form. Their callbacks clear
  stale drafts and delete confirmation. The replacement starts with the selected
  field's current value; the existing backend validates/parses its text. The edit
  callback checks the displayed (row_id, column) context and calls update_record()
  exactly once. It does not loop over independent field updates.
- Delete uses an explicit checkbox for the displayed ID and a separate submit
  action. Checking the box reruns the read-only view but does not delete. The
  handler verifies both confirmation and its bound row_id before delete_record().
  Confirmation resets on record/field changes, successful writes, logout and
  leaving management. Stale selection contexts are rejected before mutation.
- Each mutation opens a fresh mode=rw SQLite URI connection via database_path(),
  requiring the existing file and records table. contextlib.closing handles every
  path; no connection or DataFrame is cached/stored in session state. The model
  still manages its own transaction. Missing/unavailable databases and validation
  errors produce messages, and zero affected rows report a missing/stale record.
- Submit callbacks finish before the page reruns, so displayed data is re-read
  after a successful write. Startup, ordinary reruns and view changes do not
  import CSVs, migrate users, initialize tables or write records. Missing tables
  receive a setup message even if the add handler is called directly.

Checked the official [Streamlit session-state documentation](https://docs.streamlit.io/develop/api-reference/caching-and-state/st.session_state)
for callbacks and updating widget state before widgets are rebuilt. The initial
documentation connector request failed; the same official page was read directly.
Submitted values are read from widget state, while callback arguments bind only
the displayed row ID/field. No credentials or connections are kept in management
state. The only existing-test adjustment adds the new app_view widget key to the
login test's widget-state exclusion; the assertion still requires exactly the
same two custom authentication fields. All previous tests/assertions remain.

The new 21 unittest/AppTest methods use synthetic ordinary-user accounts and
temporary databases under CST1510_DB_PATH, restoring the environment afterward.
They exercise real backend helpers and verify:

- Logged-out direct access to the view and all three write handlers stops before
  database access; an expired session is rechecked on actual form submission.
- Add persists exactly one validated record, returns its ID and leaves existing
  accounts/records intact; reruns and unsubmitted forms do not repeat mutations.
- Edit changes only the chosen field of the chosen database ID. Invalid dates,
  text, fractional integer values, non-finite numbers and invalid flags fail
  without replacing/truncating saved values.
- IDs 1, 3 and 5 with duplicate place names remain distinct and correctly
  targeted. Record/field changes refresh edit inputs and clear confirmation.
- Delete without confirmation is blocked; confirmed deletion removes only the
  selected row, refreshes selection and does not repeat. Mismatched edit/delete
  contexts are rejected; externally removed rows yield actual zero-row results.
- Empty records tables can add their first row. Successful add/edit/delete clear
  confirmation. Logout clears all management keys and next login defaults to
  Explore earthquakes.
- Read connections enforce mode=ro; only submitted mutations use mode=rw. All
  tracked connections close on success and validation/SQL failure. Test-only
  check_same_thread=False permits meaningful cross-thread closure assertions.
- Missing files are not created, missing tables are not initialized, corrupt
  databases and unavailable/denied writes produce safe errors while keeping
  logout available. Fresh independent connections verify saved changes.

Focused verification:
`.\.venv\Scripts\python.exe -B -m unittest tests.test_streamlit_management -v`
passed **21 tests, 0 failed, 0 errors, 0 skipped**, in 9.831 seconds; exit 0.
The output-filtering subprocess wrapper preserved the real exit code and found
all real DATA files byte-for-byte unchanged. No real account was used and no
real record was created, edited or deleted during development/testing.

The complete suite was then run once after implementation:

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```

Result: **106 passed, 0 failed, 0 errors, 0 skipped**, in 31.187 seconds; exit 0.
This includes all 85 prior tests and the 21 management tests. The wrapper's
before/after comparisons confirmed that every real DATA file and all tested
source/test files remained unchanged during the run. Only this documentation
was subsequently updated to record results. No credentials or stored account
hashes were displayed. Streamlit emitted its existing bare-mode ScriptRunContext
warnings during AppTest; there were no uncaught application exceptions.

`git diff --check` passed. The three new Python files were also inspected and
passed in-memory compilation, whitespace and stored-credential-pattern checks.
The current change set contains only the seven intended application, test and
documentation files. Backend modules, dependencies and real DATA files are
unchanged. The requested local commit is
`Add protected earthquake record management`; no push is part of this task.

Manual CRUD verification is still pending. The assistant did not open a browser
or perform live-data management actions; successful browser registration is
recorded solely from the user's explicit report above.

Final staged review passed `git diff --cached --check`, including all new files,
and repeated `git diff --check`. The seven explicitly selected paths match their
reviewed working content after Git's line-ending normalization. Whitespace and
credential-pattern scans found no issues. No unrelated staged work or private
data was included; the local commit uses the existing configured Git identity.

## Protected Dashboard and charts - 6 December 2026

Starting checkpoint: `21dd69fa10a884affee6fa74ca3fe9366c9266e7`. The working tree
and index were clean. The user confirmed that the **browser add-edit-delete
sequence worked for a practice record**. This is user-reported manual
verification, not a check independently performed or observed by the assistant.
It supersedes the earlier pending CRUD note. Dashboard browser verification
was subsequently confirmed by the user, as recorded in the update below.

The assistant added `app_view/dashboard.py` and
`tests/test_streamlit_dashboard.py`, added Dashboard to main.py's existing
protected selector, and updated README and this log. These are the five scoped
files. Explore earthquakes remains the default; the existing management,
authentication, registration and logout implementations were preserved. No
backend, dependency or existing test/assertion was changed.

Dashboard implementation:

- require_login() executes before loading or displaying Dashboard data. The
  existing protected welcome/logout controls remain available above the view.
- Each run resolves database_path(), requires the existing database file and
  opens its URI with mode=ro, uri=True and timeout=10. contextlib.closing covers
  success and failure; the connection is closed before calculations/rendering.
  Missing records tables receive a setup error rather than an empty result.
- get_earthquakes(conn) validates and returns current stored records. The
  dashboard_minimum_magnitude widget defaults to 2.5 with step 0.1 and no
  data-dependent bounds. Filtering calls Earthquake.meets_magnitude(); equality
  is included. A seven-column table built from filtered to_dict() results is the
  single input to all metrics and charts.
- Earthquakes shown is the filtered count; Largest magnitude is pandas max;
  Median depth (km) is pandas median. Total stored object count is shown
  separately. No-match and empty cases use count zero and dashes for unavailable
  values, with no charts. Database/validation failures instead show errors and
  do not display misleading zero metrics or silently skip invalid records.
- magnitude_distribution(table) groups each magnitude by math.floor into a
  lower-inclusive, upper-exclusive unit band [n, n+1). It counts occupied bands
  and sorts their integer lower edges. st.bar_chart(sort=False) preserves this
  numerical order instead of sorting the labels alphabetically. Exact minima,
  maxima, boundaries, negative values and identical magnitudes are included once.
- The scatter input is the same table's depth_km and mag columns renamed to
  Depth (km) and Magnitude. st.scatter_chart uses those explicit x/y fields.
  Duplicate coordinate pairs are retained as separate observations; points can
  overlap visually. Both charts have visible titles and explicit axis labels.
- The interface explains that charts describe records stored in this application
  and include saved edits. Ordinary reruns read fresh data without caches, API
  fetching, CSV import, migration, initialization or writes. Source CSV/private
  account files and the backend's validation behavior are preserved.

The installed Streamlit 1.68.0 chart/metric signatures and official
[bar-chart](https://docs.streamlit.io/develop/api-reference/charts/st.bar_chart)
and [scatter-chart](https://docs.streamlit.io/develop/api-reference/charts/st.scatter_chart)
documentation were checked. Small isolated synthetic AppTest probes identified
the installed vega_lite_chart element/protobuf format and verified preserved
band order and duplicate scatter rows. Tests inspect the actual serialized Arrow
datasets and chart encoding produced by the real Streamlit chart functions.

The 17 focused tests comprise one numerical helper test and 16 unittest/AppTest
methods using synthetic accounts and temporary databases selected through
CST1510_DB_PATH, restoring the environment afterward. Coverage includes:

- Logged-out entry-point and direct-view access cannot load or display data;
  logout removes metrics/charts and blocks subsequent adapter calls.
- Metrics match independently calculated Python max and statistics.median
  results. Exact thresholds and values outside the dataset range affect all
  metrics and both chart inputs consistently.
- Histogram labels/counts, numerical order, sum of counts and adjacent floating
  point values around band edges are checked. Negative, minimum, maximum and
  two-digit bands are covered. The helper leaves its input table unchanged.
- Actual scatter payloads contain the expected depth/magnitude pairs, including
  duplicate coordinates, and chart specifications contain the expected axes.
- Empty data, no matches, restoration after no matches, a single record and
  identical magnitudes have correct metrics and chart presence/counts.
- Saved backend add/edit/delete operations appear on an ordinary Dashboard
  rerun. A real temporary-database management-form edit also appears after
  switching back to Dashboard.
- Missing files/directories are not created. Corrupt databases, missing tables,
  invalid schemas, denied reads and connection failures are distinct errors.
  An invalid record below the filter threshold still causes validation failure.
- Read-only enforcement and actual closure are checked on normal runs and
  query/validation failures. Test-only check_same_thread=False permits closure
  assertions from the unittest thread. Dashboard interactions preserve complete
  temporary database bytes, including stored account data.

Focused verification:
`.\.venv\Scripts\python.exe -B -m unittest tests.test_streamlit_dashboard -v`
passed **17 tests, 0 failed, 0 errors, 0 skipped**, in 9.741 seconds; exit 0.
The output-filtering subprocess wrapper preserved the actual exit code and
confirmed all real DATA files were byte-for-byte unchanged. No real account or
real-data management action was used for these tests.

The complete suite was then run once after implementation:

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```

Result: **123 passed, 0 failed, 0 errors, 0 skipped**, in 48.585 seconds; exit 0.
This includes all 106 existing tests unchanged and 17 new Dashboard tests. The
output-filtering wrapper propagated the real exit code and confirmed all real
DATA files and tested source/test files were byte-for-byte unchanged during the
run. Only documentation was updated afterward to record results. No passwords
or stored account hashes were displayed. AppTest emitted its existing bare-mode
ScriptRunContext warnings; no uncaught application exceptions remained.

`git diff --check` passed. Both new Python files were inspected and passed
in-memory compilation, whitespace and stored-credential-pattern checks. Existing
backend modules, dependencies, management implementation and test files are
unchanged. The selected change set is restricted to the five scoped files.

Dashboard browser verification is now recorded as user-reported success in the
update below. The assistant verified chart datasets/specifications through
AppTest and did not independently verify visual browser rendering. The user's
practice-record CRUD check is recorded separately above. The requested local
commit was `Add earthquake dashboard and charts`; no push was part of that task.

Final Dashboard review: `git diff --cached --check` passed for all five selected
paths, including both new files, and `git diff --check` passed again. Staged
contents match the reviewed working files after line-ending normalization;
whitespace and credential-pattern scans found no issues. Private DATA files,
backups, environment files and unrelated work are excluded from this checkpoint.

## User-reported Dashboard browser verification - 6 December 2026

The user confirmed that the Dashboard browser checklist worked. This is
user-reported manual verification; the assistant did not perform or observe the
browser check. No numerical observations were supplied or inferred. This report
replaces the Dashboard's previously pending browser-verification status.

The verified source checkpoint is
`2ebd8268a509b93228bd5ef2ec540c842660a8ec`, whose recorded complete suite result is
**123 passed, 0 failed, 0 errors, 0 skipped**. This update changes only this log;
no application code or data was changed, and no test rerun was needed for this
documentation-only update.

## Turkey–Syria regional earthquake study - 6 December 2026

The user explicitly approved replacing the demonstration dataset with a regional
historical study and requested implementation, a verified backup, actual import,
tests and one local commit. The project root was confirmed as
`C:\Users\lildr\OneDrive\Desktop\CST1510\Week 08 - Pulling Real Data\CST1510_CW2`.
The starting branch was `main` at
`7b3503420d5936876548cc8fc2c8093059b08850`; the working tree and index were clean.
No applicable AGENTS.md was found. Existing fetch, import, schema, database,
record/authentication modules, backup helpers, README and relevant tests were
read. The configured database resolved to this project's `DATA/app.db`, with
500 records and two accounts before replacement.

The project originally used the lecturer's demonstration dataset. The user
selected the Turkey–Syria historical study; the assistant adapted its workflow
and tests. This entry records assistance and verification, not an independently
written assessed analysis or a claim that every regional event was an aftershock.

Source validation and staging:

- Checked the [USGS API documentation](https://earthquake.usgs.gov/fdsnws/event/1/)
  for the count endpoint, inclusive end time, 20,000-event query limit and
  one-based pagination offsets.
- Replaced the old magnitude-2.5/500-event query configuration with earthquake
  events in 35–40 degrees north, 34–41 degrees east, magnitude at least 4.0,
  ordered by ascending time. The API query runs from February 1 through March 1,
  2023 UTC inclusively; export explicitly excludes events exactly at March 1.
- `download_study()` validates source IDs, event type, original millisecond UTC
  timestamps, coordinates and magnitude, then calls the existing seven-field
  record validation. It rejects invalid/missing values and duplicate source IDs.
  Different source IDs are retained even if the displayed fields are identical.
  General CRUD validation and the Earthquake class were not changed.
- Pagination has no total-record cap. Full page lengths, unique IDs and matching
  count-endpoint results before/after download are required. Count differences,
  incomplete responses and invalid events fail before publication. The legacy
  Week 8 cleaning helpers remain available for their existing tests; the study
  workflow does not use their row-dropping behavior.
- `stage_study()` writes only a new ignored candidate directory. Its public
  manifest includes the exact query/page requests, boundaries, UTC retrieval
  time, source/exported IDs, original source validation fields and coordinates,
  reconciled counts, end-boundary exclusions and CSV SHA-256. The seven CSV
  columns/order and their numeric types remain compatible with the application.
  Application timestamps use the established whole-second UTC normalization;
  exact source millisecond timestamps remain in the manifest.

The first live staging attempt was safely rejected because the paginated USGS
response omitted `metadata.count`. A diagnostic request found 458 actual features
and pagination metadata (`limit`/`offset`), while both matching count requests
returned 458. The validator was corrected to accept this observed response
format: actual page length and both independent count requests remain mandatory;
metadata count, when supplied, must agree. A focused regression test was added.
The failed staging attempt left the real CSV, database, manifest state and
private account file byte-for-byte unchanged. No invalid candidate was installed.

Final live-fetch verification (separate from mocked automated tests):

```powershell
.\.venv\Scripts\python.exe -B fetch_data.py
```

This produced `DATA/candidates/turkey-syria-82mlug79/` at
`2026-12-06T10:58:01.960941Z`. The successful staging run also left all existing
live files unchanged. Revalidation before installation established:

- API count before/after: **458 / 458**.
- Downloaded / unique source IDs / exported CSV rows: **458 / 458 / 458**.
- Events excluded at the exact March 1 boundary: **0**.
- Original source UTC range: **2023-02-03T11:05:09.361Z** through
  **2023-02-28T23:32:10.728Z**.
- CSV UTC range: **2023-02-03 11:05:09** through **2023-02-28 23:32:10**.
- Magnitude range: **4.0–7.8**.

Replacement and preservation:

- Windows process inspection found zero running Streamlit processes, including
  a second check immediately before replacement. The CLI's
  `--streamlit-stopped` flag records the operator's confirmation; it does not
  itself stop processes.
- The existing `load_csv()` and mutation helpers commit internally. The new
  study installer therefore owns its records-only DELETE/INSERT transaction
  directly, reusing validation instead of nesting a committing helper. It uses
  `BEGIN IMMEDIATE`, parameterized INSERT values and an existing-file writable
  SQLite connection with explicit cleanup. It never runs account migration,
  creates tables or resets the schema.
- Backups use SQLite's backup API, integrity checks and private comparisons of
  schema/table contents (including row identifiers). CSV/account/manifest copies
  are verified byte-for-byte. The installer rechecks that the database/files
  have not changed after backup before proceeding.
- The database and two published files are not one atomic resource. A durable
  ignored recovery journal is written before mutation, then CSV and manifest
  are individually published by file rename before the database commit. Handled
  failures roll back and restore the verified previous database/files. A process
  interruption or sustained recovery failure leaves the journal for explicit
  `--recover-study --streamlit-stopped` recovery and blocks a new study import.
  The user must keep Streamlit stopped while that journal remains.

Actual installation command:

```powershell
.\.venv\Scripts\python.exe -B load_data.py --study-candidate '.\DATA\candidates\turkey-syria-82mlug79' --streamlit-stopped
```

Exit status was 0. The verified backup is
`DATA/backups/20261206T105847776893Z/`, containing the previous 500-record
database, original CSV and private account file. No previous manifest existed.
The imported database has **458** records, with the same date/magnitude ranges
as the CSV; SQLite integrity verification passed. A separate read-only
post-install check confirmed **both account rows, roles and password hashes were
identical**, the schema and all other tables were identical, and `users.txt` was
byte-for-byte unchanged. Only counts and comparison results were displayed;
no real account values or hashes were printed. Account migration was not run.

The protected application description and README now describe the actual study,
snapshot count/date, provenance and saved-edit behavior. Existing authentication,
registration, logout, Earthquake methods, CRUD and Dashboard calculations remain
unchanged. The public CSV and manifest use LF through `.gitattributes`, keeping
the CSV checksum reproducible on Windows. `.gitignore` now also excludes study
candidates, the recovery journal and temporary publication files.

Automated verification used mocked network responses and temporary databases
with synthetic accounts. The 31 added tests cover exact query/pagination,
inclusive/exclusive boundaries, malformed/failed downloads, count discrepancies,
source-ID handling, candidate checksum/provenance, configured database paths,
backup verification, database and file publication failures, commit/finalization
failures, interrupted recovery and account/other-table preservation. All 123
existing tests/assertions were retained. No demo-specific exact-row-count
assertion required replacement; the existing lab minimum-size check still passes.

Focused runs:

- Study plus existing regression/migration tests initially passed 40 tests in
  2.525 seconds, with zero failures/errors/skips.
- Expanded study checks passed 30 tests in 1.256 seconds before the live metadata
  discovery. After its regression was added, all **31 study tests passed in
  1.313 seconds**, with zero failures/errors/skips.
- All focused wrappers confirmed the real DATA files were unchanged by tests.

Complete suite, run once after implementation and the actual import:

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```

Result: **154 passed, 0 failed, 0 errors, 0 skipped**, in **51.383 seconds**;
exit 0. The output-filtering wrapper propagated the actual exit code, confirmed
all real DATA files were byte-for-byte unchanged by the run and confirmed the
tested source/test files did not change during it. Only documentation was updated
afterward. In-memory compilation, `git diff --check`, inspection of new files,
published CSV/manifest revalidation and private/temporary-path ignore checks
passed. Dependencies did not change.

The user had previously reported successful Dashboard browser verification on
the earlier dataset. **Browser verification of this newly imported study remains
pending**; the assistant did not perform it. Catalogue revisions may change a
future fetch, so manifests record actual counts rather than promising a fixed
future result. The requested checkpoint is local only; no push is part of this
study task.

Future explicit reproduction (after stopping Streamlit):

```powershell
.\.venv\Scripts\python.exe -B load_data.py --study --streamlit-stopped
```

## Resumed checkpoint and collection analysis - 8 December 2026

The user requested checkpoint recovery first, followed by one useful integrated
object-oriented extension if missing, tests, documentation and a reviewed local
commit for a later browser check. Work resumed in the explicitly named folder:
`C:\Users\lildr\OneDrive\Desktop\CST1510\Week 08 - Pulling Real Data\CST1510_CW2`.
The assistant implemented the extension and verification described here; no
assessed report sections were written.

Recovered checkpoint, before application changes:

- Read the README, applicable instruction locations, recent Git history/status
  and latest assistance-log entries. No applicable `AGENTS.md` was found.
- `main`, `origin/main` and `origin/HEAD` pointed to
  `fb606ff2b9163aac84fe6244dc3f604928ebe374` (`Add validated Turkey-Syria earthquake
  study`), with a clean working tree/index. A read-only `git ls-remote --heads
  origin main` confirmed the remote branch at the same commit. The earlier log's
  local-only intention was therefore distinguished from the actual remote state.
  Git's ownership check was handled with a per-command exception for this exact
  user-selected folder; no global Git configuration was changed.
- The latest recorded complete suite was **154 passed, 0 failed, 0 errors,
  0 skipped in 51.383 seconds** after study installation on 6 December, rather
  than the older 123-test Dashboard result.
- Revalidated the published CSV/manifest with the existing read-only
  `read_study_candidate(DATA)` helper and network requests blocked. The manifest
  checksum, seven columns, source events, query, IDs, pagination and reconciled
  counts all passed. Counts before/after download, fetched, unique and exported
  were all **458**, with **0** end-boundary exclusions. Retrieval was recorded at
  `2026-12-06T10:58:01.960941Z`.
- Opened the configured `DATA/app.db` using SQLite `mode=ro`. Its **458** records
  matched the validated CSV exactly in row-ID order; schema columns matched and
  SQLite integrity returned `ok`. CSV/database UTC range was
  **2023-02-03 11:05:09 through 2023-02-28 23:32:10**, magnitude **4.0–7.8**.
  Original source times in the manifest ran from
  `2023-02-03T11:05:09.361Z` to `2023-02-28T23:32:10.728Z`.
- Only the account count (**2**) was displayed, without real account values or
  hashes. No recovery journal remained. Replacement was complete and consistent;
  no live data was fetched, migrated or replaced during this task.
- Inspected application sources, excluding tests: `Earthquake` was the only
  application class. There was no equivalent integrated collection-analysis class.

Implementation:

- Added `EarthquakeAnalysis` in `app_model/analysis.py`. Its constructor stores
  `list(earthquakes)`: an independent collection retaining the supplied event
  objects. It does not deep-copy events or open a database.
- `filter_magnitude(minimum)` calls each object's inclusive `meets_magnitude()`
  method and returns a new analysis in the same order. It leaves the original
  collection unchanged. `to_records()` delegates to each event's `to_dict()`.
- `statistics()` returns `count`, `max_magnitude` and `median_depth_km`, using
  Python's standard-library median. Empty data returns `0`, `None`, `None`.
- `app_view/dashboard.py::show_dashboard()` constructs the analysis after its
  existing database read/close, then uses the filtered object's statistics for
  metrics and exports for both existing charts. Empty results still show zero,
  dashes and no charts; zero-valued measurements remain numbers.
- `main.py::show_earthquakes()` uses the class for its duplicated filtering and
  table export. Its selector still calls the selected `Earthquake.summary()`.
  `Earthquake` describes one event; `EarthquakeAnalysis` answers questions about
  a collection. This is composition: the analysis holds event objects.
- Chart definitions, seven-field exports, authentication/session protection,
  logout, error handling and CRUD's actual database row IDs retain their existing
  behavior. Database access stays outside the analysis class. No dependencies
  or interface features were added.

Verification used synthetic objects and disposable databases. Added 11 unit
tests covering independent input/filtered lists, retained event identity,
iterators, exact magnitude boundaries, method delegation, independent exports,
odd/even medians, singleton/zero/negative values, duplicates and empty results.
The four-event fixture has depths `20, 2, 8, 40`, so its median is explicitly
checked as **14**; filtering to the three larger magnitudes leaves `2, 8, 40`,
with median **8**. One added AppTest checks depths `10, 2, 40, 8` display median
**9**, then verifies magnitude/depth zero display as numbers. Existing Dashboard
and explorer coverage was retained. An AST comparison confirmed all **154**
existing test methods and their helper methods retain their executable contents;
one obsolete comment about pandas calculations was corrected.

Focused checks:

```powershell
.\.venv\Scripts\python.exe -B -m unittest tests.test_analysis tests.test_earthquake tests.test_streamlit_dashboard tests.test_streamlit_earthquakes -v
```

Result: **61 passed, 0 failed, 0 errors, 0 skipped**, in **19.038 seconds**, exit 0.

Complete suite after integration:

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```

Result: **166 passed, 0 failed, 0 errors, 0 skipped**, in **50.865 seconds**, exit 0.
The verification wrapper propagated each subprocess's real exit code and
checked that source/tests stayed unchanged during each run. SHA-256 comparisons
confirmed all **11** real DATA files, including public data, the database, private
account file, backups and staged candidates, were unchanged during each run and
from the initial recovered checkpoint. AppTest emitted its existing bare-mode
`ScriptRunContext` warnings; the suite reported no uncaught application errors.
Only documentation was updated after the completed suite.

Final review covers the seven scoped files: the new class/test module,
`main.py`, Dashboard/test updates, README and this log. Changed/new Python files
passed in-memory compilation and trailing-whitespace checks. Working and staged
diff whitespace checks passed. The reviewed commit excludes real DATA files,
private credentials, databases, backups, environments and temporary test logs.
The commit is kept local for the browser check; no push is part of this task.
There is no implementation blocker. Browser verification of the imported study
and this integration remains pending; earlier user-reported browser success was
on the preceding dataset and is not claimed as verification of this change.

## User-reported study and analysis browser checks - 8 December 2026

The user confirmed the following browser checks after the collection-analysis
commit `510b31a7f773d78400749a675494b7d446ea0f7e`:

- Explorer at minimum magnitude **4.0** showed **458** records.
- Selecting an earthquake showed the matching summary.
- Dashboard at **4.0** showed **458** records, maximum magnitude **7.8** and both
  charts.
- Both views handled minimum magnitude **8.0** without errors or stale results.
- Returning to **4.0** restored **458** records.

These are user-reported manual observations, not browser checks performed or
observed by the assistant. No median-depth observation or additional browser
result was supplied or inferred. They replace the pending status for these
study/analysis checks. The recorded automated result for the source revision
remains **166 passed, 0 failed, 0 errors, 0 skipped in 50.865 seconds**.

This checkpoint updates only the assistance log. It changes no application code
or data and does not require a test rerun. The requested independent installation
verification will use a separate checkout and a new environment.

## Fresh-checkout installation verification - 8 December 2026

The user requested an independent installation check, correction only of
demonstrated setup problems, documentation and a normal push from the original
repository. The original working tree was clean at the reported analysis commit
`510b31a7f773d78400749a675494b7d446ea0f7e`. The browser observations above were
reviewed and committed first as
`e25c9a09596b8c4ce04573e03bf875e1486c4260`
(`Record user-reported study browser verification`).

The exact committed revision tested was
**`e25c9a09596b8c4ce04573e03bf875e1486c4260`**. It was checked out detached in
`C:\Users\lildr\AppData\Local\Temp\cst1510-fresh-28nwnouy`.
The application/test source and requirements at that revision are the same as
the analysis commit; the intervening change was documentation only. The final
results documentation is later than the tested revision and does not change
that executable source or dependency specification.

Isolation and setup:

- Read the README, loader implementation/CLI, project instructions and relevant
  Streamlit environment/testing guidance. No applicable `AGENTS.md` was found.
- A local-copy `git clone --no-hardlinks --no-checkout` attempt returned exit
  128. The subsequent transport-based clone succeeded:

  ```powershell
  git -c 'safe.directory=C:/Users/lildr/OneDrive/Desktop/CST1510/Week 08 - Pulling Real Data/CST1510_CW2' clone --no-local --no-checkout 'C:\Users\lildr\OneDrive\Desktop\CST1510\Week 08 - Pulling Real Data\CST1510_CW2' 'C:\Users\lildr\AppData\Local\Temp\cst1510-fresh-28nwnouy'
  git -C 'C:\Users\lildr\AppData\Local\Temp\cst1510-fresh-28nwnouy' checkout --detach e25c9a09596b8c4ce04573e03bf875e1486c4260
  ```

- Verified that the clone initially contained only the public CSV and manifest
  under DATA, with no database, `users.txt`, `.venv`, `.env` or Streamlit secrets.
  No existing environment or private files were copied. No push was made from
  the temporary clone.
- A local verification launcher created a child environment with inherited
  `CST1510_DB_PATH` removed before any database operation. It also removed
  `PYTHONPATH`, `PYTHONHOME` and `VIRTUAL_ENV`, disabled user site-packages, and
  confined temporary files, profile/AppData paths and logs to the checkout's
  ignored `.verification/` folder. pip's external cache/config and version check
  were disabled. No global Windows environment settings were changed.
- Before setup, asserted that `database_path().resolve()` was exactly the
  clone's `DATA/app.db`, inside the checkout and absent. Also verified the fresh
  interpreter, disabled system/user site-packages, and isolated temp/profile
  paths. The CSV/manifest passed local provenance/checksum revalidation with
  catalogue network requests blocked.

The effective commands below were executed from the isolated checkout through
that launcher, which preserved exit codes and retained logs inside the clone.
The base interpreter was
`C:\Users\lildr\AppData\Local\Programs\Python\Python312\python.exe`:

```powershell
& 'C:\Users\lildr\AppData\Local\Programs\Python\Python312\python.exe' -B -m venv .venv
.\.venv\Scripts\python.exe -B -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -B -m pip check
.\.venv\Scripts\python.exe -B load_data.py --help
.\.venv\Scripts\python.exe -B load_data.py
```

All returned exit 0. Dependencies were downloaded and installed into the new
environment; `pip check` reported **No broken requirements found**. The existing
README already documented the required loader step; no missing required setup
step or dependency defect was found. Its fresh-checkout sequence is now collected
in one place, with an explicit check of the database target before initialization.

Versions actually installed: **Python 3.12.10**, **pip 25.0.1**,
**Streamlit 1.68.0**, **pandas 2.3.3**, **requests 2.34.2**,
**bcrypt 5.1.0**, **NumPy 2.5.5**, **Altair 6.4.0** and **PyArrow 26.0.1**.
The existing dependency constraints were left unchanged.

Before initialization, automated AppTest attempts to register and log in both
reported the expected missing-database setup error, without creating a database
or account file. The default loader then created the tables and imported
**458 records**, migrated **0 accounts**, and succeeded with `users.txt` absent.
Its backup stayed inside the clone. All database records matched the validated
CSV in row-ID order, the manifest exported count was **458**, SQLite integrity
was `ok`, and the initial account count was zero. No USGS replacement fetch or
study-replacement command was run.

Automated smoke verification used one disposable account and one synthetic
earthquake in the isolated database. All **12 checks passed** in **2.584 seconds**:
initial dataset/empty account table; logged-out protection; real form registration
with a bcrypt hash and ordinary role; login and session rerun; Explorer count
and matching selected summary; Explorer **4.0 → 8.0 → 4.0**; Dashboard metrics and
both serialized chart datasets; the same Dashboard filter sequence; add to
**459**; edit the actual newly created row ID; confirmed delete restoring the
exact **458 original rows and IDs**; and Dashboard refresh/logout protection.
At magnitude **4.0**, automated metrics were count **458**, maximum **7.8** and
median depth **10.0 km**. At **8.0**, no stale rows, summaries or charts remained.
`users.txt` remained absent, and public CSV/manifest bytes were unchanged. These
are automated observations, separate from the user's browser observations.

A separate localhost-only server check executed:

```powershell
.\.venv\Scripts\python.exe -B -m streamlit run main.py --server.headless=true --server.address=127.0.0.1 --server.port=59702 --server.enableAgentApi=true
```

The health endpoint returned `ok`; the running agent API returned a `ready`
login-page snapshot with no protected content or exception. Its runtime protocol
was fetched and inspected, the console had no traceback/new warning, and the
verification process stopped its server afterward. This was not a deployment.

The existing complete suite was run **once** in the new environment:

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```

Result: **166 passed, 0 failed, 0 errors, 0 skipped in 38.562 seconds**, exit 0.
All five initialized DATA files in the clone were unchanged by the suite. All
**11 real DATA files in the original project** also matched their pre-task
SHA-256 snapshots, including the database, public dataset, private account file,
backups and candidate files. AppTest emitted its existing bare-mode
`ScriptRunContext` warning. No application/dependency/test correction was needed,
so no duplicate complete-suite run was performed.

Only README and this log were updated after verification. They distinguish the
tested source revision from later documentation-only commits. Outgoing changes
are reviewed for scope and whitespace; no database, private account, backup,
secret, environment or temporary verification artifact is included. The user
authorized a normal push to the existing `origin/main` from the original
repository, followed by remote SHA verification.

Deployment remains separate work. Official [Community Cloud file-organization
documentation](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/file-organization)
states that the platform runs the Streamlit entrypoint. This project does not
automatically run its loader, and its ignored database is absent from a fresh
deployment. A future cloud bootstrap must explicitly initialize the database
from the committed CSV before protected reads, then preserve existing data on
subsequent runs. No bootstrap was added in this batch. Official [local storage
guidance](https://docs.streamlit.io/develop/concepts/connections/connecting-to-data)
also says local-file persistence is not guaranteed; durable storage is needed
if registered accounts and saved edits must survive loss of those files.

## Safe cloud-demo readiness - 8 December 2026

The user requested deployment readiness only: preserve the verified local app,
initialize an isolated demo from committed public files when absent, assess
public registration/shared CRUD, add temporary-data tests and document storage
limitations. The user explicitly prohibited deployment, spending and automatic
pushing. The assistant inspected the existing entrypoint, database/schema/loader,
authentication/session and management code, requirements, README and tests, and
used the developing-with-streamlit skill. No applicable AGENTS.md was found.
The starting worktree was clean at local/remote checkpoint
`533a721ae44355e1d208be11d5b77dc807662fec`. All 11 original DATA files were hashed
before work. The earlier 166-test fresh-checkout result remains historical;
the current results are recorded below.

Security assessment: local registration creates ordinary accounts, but every
authenticated account can edit/delete the shared study. CRUD does not enforce
record ownership or authorization roles; login/registration have no application
rate limiting or account verification. Publicly enabling those controls would
permit unrestricted shared writes. The assistant therefore implemented a
separate anonymous, read-only demo. No real account, password, API key or paid
service was used in its verification.

Implementation authored with AI assistance:

- `cloud_demo.py` is the proposed public Streamlit entrypoint. It shows only
  Explorer and Dashboard, with a prominent warning that demo storage, accounts
  and edits would be temporary and may disappear on restart. Registration and
  edits are explicitly disabled; there are no account forms, management
  callbacks or local-mode switches, and no authenticated session is granted.
- `app_model/demo.py` fixes its database at `.cloud_demo/app.db` in the checkout,
  ignores `CST1510_DB_PATH` and refuses redirected paths. Only an absent demo file
  triggers `read_study_candidate()` validation of the committed CSV/manifest,
  existing `create_user_table()` with zero accounts, and existing `load_csv()`
  on a private temporary database. Row equality and SQLite integrity are checked
  before an exclusive hard link publishes the complete file. Concurrent starts
  cannot overwrite the first published database. The code never invokes legacy
  account migration, backup, USGS retrieval or local dataset replacement.
- Existing demo files are opened read-only, checked for the demo marker,
  records schema, empty users table and integrity. Corrupt/unexpected files are
  reported without reset. Existing records and intentional empty tables survive
  reruns; losing the demo file recreates only the public seed. Failure before
  publication leaves no live partial file. A killed build can leave an ignored
  temporary file. Hard-link support is required; unsupported publication fails
  safely. This is not a durable-storage guarantee.
- `app_view/explore.py` extracts the existing explorer rendering and adds a
  descriptive dataframe alternative text. `app_view/dashboard.py` separates
  its existing rendering into `render_dashboard_data()`. Local `main.py` retains
  its login guard, database reads and error handling, and calls the explorer
  renderer. The demo calls the same rendering functions with public objects.
  Inclusive filtering, event summaries, all seven fields, metrics and chart
  definitions are retained. Local registration, session/logout and CRUD using
  actual database row IDs are unchanged.
- `.gitignore` excludes `.cloud_demo/`; `app_model/records.py` changes only the
  loader docstring to explain its new use on an unpublished demo database.
  Requirements and existing test files are unchanged. README explains the two
  entrypoints, initial setup, security decision and remaining persistence gap.

The assistant added `tests/test_demo.py` (14 checks) and
`tests/test_streamlit_demo.py` (6 checks). Small disposable fixtures contain
magnitudes 4, 5 and 7 and depths 2, 8 and 20, giving count 3, maximum 7 and median
8. Fixtures protect a synthetic local database/private-file sentinel and make
network, migration and account/write callbacks raise if the demo invokes them.
Coverage includes absent startup, concurrent first visits, repeated reads and
closed read-only connections, restart preservation, loss/recreation, corrupt or
redirected database files, missing/tampered public files, source changes during
loading, publication failure and account-containing files. AppTest verifies the
warning, seven fields, summaries, metrics/charts and **4.0 → 8.0 → 4.0**, independent
sessions, continued local login protection and rejection of forged local-mode
session/query values. One test copies only the real public CSV/manifest into a
temporary fixture and verifies all 458 records and their range; it never imports
into the original database.

Actual commands and automated results in the existing local environment:

```powershell
.\.venv\Scripts\python.exe -B -m unittest tests.test_demo tests.test_streamlit_demo tests.test_streamlit_earthquakes tests.test_streamlit_dashboard -v
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```

- Focused suite: **57 passed in 17.606 seconds**, exit 0.
- Complete suite: **186 passed in 42.879 seconds**, exit 0; **0 failures,
  0 errors, 0 skips**. All 166 previous tests remain, plus 20 new tests.
- Complete suite ran once after integration. Source/tests did not change during
  or after that run; subsequent project edits only document results. The existing
  AppTest bare-mode `ScriptRunContext` warning is not a test failure.
- Versions actually used: **Python 3.12.10**, **Streamlit 1.68.0**, **pandas 2.3.3**,
  **requests 2.34.2**, **bcrypt 5.0.0**. This existing environment differs from the
  earlier fresh-checkout environment's bcrypt 5.1.0. No dependency was changed.

A separate automated runtime check copied public source and only
`DATA/raw.csv`/`DATA/dataset_manifest.json` into an OS temporary directory, with
isolated process profile/temp paths. It copied no database, private account
file, environment or secrets. The process deliberately received a
`CST1510_DB_PATH` pointing to a synthetic sentinel, which was ignored and left
unchanged. Using the existing environment's interpreter from that public copy,
the final runtime command was:

```powershell
python.exe -B -m streamlit run cloud_demo.py --server.headless=true --server.address=127.0.0.1 --server.port=50143 --server.enableAgentApi=true
```

The agent API was enabled only for this localhost verification, not in project
configuration. The health endpoint returned `ok`; the runtime protocol was
fetched and inspected. Initial startup had already created a complete demo with
**458 records and zero accounts**, without `DATA/app.db` or `users.txt` in the
copy. A subsequent server start and interactions preserved the demo database
bytes. Explorer and Dashboard passed **4.0 → 8.0 → 4.0**, the selected magnitude-7.8
event summary matched, Dashboard showed **458 / 7.8 / 10.0 km** and both charts,
and empty results removed stale data/charts. All snapshots were ready, showed
the temporary-storage warning, and had no account or write controls. Two early
runtime-harness assertions assumed AppTest's string metrics/chart element names;
the inspected API instead returned numeric metrics and `bar_chart`/`scatter_chart`.
Correcting only those temporary harness assertions produced a fully passing
runtime check. No application change or extra complete-suite run was needed.
Console output contained no traceback/new warning, and every verification
server was stopped. These are automated results, not user browser observations
or a Community Cloud deployment test.

Static type checking was attempted using a separate disposable tool environment.
Installation of `ty` failed with package-index connection resets, including a
direct PyPI retry, so no static type-check result is claimed. All changed Python
files parsed successfully. Diff review, `git diff --check`, and explicit whitespace
checks including new files passed. The public runtime copy matched the tested
source. SHA-256 comparisons confirmed **all 11 original DATA files unchanged**,
including the 458-record database, CSV, manifest, private account file, backups
and candidates. No database, account, environment, secret or temporary runtime
artifact is part of the change. Git's repository ownership check was handled
with a per-command `safe.directory` value, without changing global Git settings.

Readiness conclusion: this is suitable for a public **read-only** demonstration
using `cloud_demo.py`, subject to validating startup on the actual Community
Cloud host after deployment is authorized. `main.py` is still for local use.
The absent-database bootstrap is implemented; durable cloud account/record
storage is not. Community Cloud [does not guarantee local-file persistence](https://docs.streamlit.io/develop/concepts/connections/connecting-to-data).
Persistent storage, backups/recovery, stronger account controls, write
authorization and abuse controls remain necessary before enabling public
accounts or edits. This work is not a penetration test or availability/load
assessment. No deployment, paid operation, push or new commit was performed;
the reviewed change remains local for the user's review. No assessed report
sections were written.

## Authorized cloud-demo commit and push review - 8 December 2026

The user subsequently authorized committing the verified demo with the exact
message **Add safe read-only Streamlit cloud demo**, followed by a normal push
to the existing `origin/main` and remote SHA verification. This supersedes the
earlier instruction to keep the change uncommitted and unpushed. Deployment,
creating accounts, enabling public writes and purchasing services remain outside
the authorized work.

The assistant reviewed the complete tracked diff and all five new files, plus
the existing schema, database-path and public-study validation helpers. No
application, dependency or test correction was needed. The demo reads only its
fixed `.cloud_demo/app.db`, ignores the local override, never migrates private
accounts and rejects databases containing users. Its entrypoint exposes only
public exploration/dashboard controls. Local authentication and write handlers
are not reachable through demo navigation or mode switches. The existing tests
cover attempts to enable local controls through session/query values.

Both `DATA/raw.csv` and `DATA/dataset_manifest.json` are tracked and match their
committed bytes. Read-only provenance validation reconfirmed **458** records,
UTC range **2023-02-03 11:05:09** through **2023-02-28 23:32:10**, and maximum
magnitude **7.8**. Nine representative ignore checks passed for the demo folder,
databases, private accounts, backups, environment secrets, Streamlit secrets and
the virtual environment. No private database, account file, backup, environment
or secret is tracked or included in the reviewed changes. The public runtime
verification copy still matches the application files it exercised. All **11
original DATA files** still match their previous SHA-256 snapshots.

The assistant inspected the saved test logs: **57 focused tests passed in
17.606 seconds** and **186 complete-suite tests passed in 42.879 seconds**, with
no failures, errors or skips. The preceding automated startup/restart and
filter/summary/chart results remain the runtime evidence. Tests were not rerun
for this documentation-only follow-up. Static type checking remains unverified
because of the earlier tool-install connection failure.

README correctly distinguishes local `main.py` with explicit loader setup from
`cloud_demo.py`, which initializes only its isolated public database. Its stale
"not pushed" status was removed; no deployment is claimed. Before staging, both
local HEAD and remote main were `533a721ae44355e1d208be11d5b77dc807662fec`, and the
existing push destination was `https://github.com/sopranosimon-bot/CST1510_CW2.git`.
Only the 11 reviewed application, test, documentation and ignore-rule files are
authorized for this commit. The final commit SHA and post-push remote comparison
are reported in the assistant's completion message. Actual Community Cloud
startup, filesystem compatibility and durable storage remain unverified; no
deployment or public account/write capability is enabled by this push.

## Final public-demo stopping checkpoint - 8 December 2026

The user supplied the verified public deployment URL:
[CST1510 Earthquake Explorer](https://cst1510-earthquake-explorer.streamlit.app/)
and reported successful live Dashboard checks. This is **user-reported manual
verification**. The assistant did not independently observe or repeat those
live checks. No individual live-check steps or metric values were supplied in
this confirmation, so the earlier local browser and automated test results
remain separate evidence.

At the user's request, the assistant added the public URL and its verification
status to README, updated its outdated deployment-status wording, and recorded
this stopping checkpoint. The starting worktree was clean at
`ef15f7ac1aaf3b69d48acabb01a06af568afee3a` (the previously pushed read-only demo).
Only `README.md` and `ASSISTANCE_LOG.md` are included in this documentation change.

The existing automated evidence remains **186 complete-suite tests passed** and
**57 focused tests passed**, with successful local startup/restart checks. No
tests or deployment were rerun for this documentation-only checkpoint. No
application code, accounts, private data or public dataset files were changed.
Temporary cloud storage and disabled public registration/CRUD remain as
documented; successful live Dashboard checks do not establish durable storage.

The user authorized a reviewed documentation commit and a normal push to
`origin/main`, without force-pushing. The final commit SHA, push outcome,
local/remote SHA comparison and clean-worktree result are reported in the
assistant's completion message. All assistance in this checkpoint was limited
to documentation, read-only verification and the authorized Git operations.
