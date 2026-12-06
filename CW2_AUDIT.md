# CST1510 CW2 audit

Audit date: 6 December 2026. **Verdict: the Week 8–9 project works under its existing tests; the full database-backed coursework application is incomplete.**

The requested `Desktop\CW2 1500` location does not exist. The matching materials are under `C:\Users\lildr\OneDrive\Desktop\CST1510`. The audited main project is:

`C:\Users\lildr\OneDrive\Desktop\CST1510\Week 08 - Pulling Real Data\CST1510_CW2`

Both workspace files select this project. The separate top-level `CST1510_CW2` is an equivalent copy, apart from line endings, with the same Git history.

**Scope.** Inspected Weeks 8–12 READMEs, six labs, 21 walkthroughs, the standalone Week 9 notebook, examples/demos, teaching HTML/image, the 16-page SQL handout, project files, database modules and local Git histories. All 99 Python files compile; 258 notebook cells were checked without execution. PDF text was extracted; layout was not verified. No formal assignment brief or marking rubric was found.

| Stage | Evidence and status |
|---|---|
| Week 8: acquire and clean data | **Implemented; saved output verified.** `fetch_data.py` fetches USGS GeoJSON, flattens and cleans it, and saves CSV. `DATA/raw.csv` has 500 rows, seven columns, four numeric columns and six magnitude-type categories; no missing values or duplicate rows. Earthquakes are an explicitly permitted lab choice. |
| Week 9: authentication | **Implemented and tested.** bcrypt, registration/login, random salts, duplicate/username/password validation, 72-byte limit, hidden password entry and generic login failures. The private account file passes structural validation; real credentials were not used in tests. |
| Week 10: database | **Not implemented in the main project.** No `app_model/`, `load_data.py` or `DATA/app.db`. User migration, database authentication, record search and create/read/update/delete operations are missing. |
| Week 11: web application | **Not implemented.** No `main.py`, `pages/` or `app_model/session.py`. Web login, protected Data/search/sort, Dashboard/charts and Manage are missing. The lab identifies Steps 1–4 as core, with Dashboard/Manage to finish before Week 12. |
| Week 12: finish and AI | **Partial.** README/requirements cover Weeks 8–9, not the final app. AI helper, Ask AI page and example secrets configuration are absent. AI's graded status is unresolved. |

**Verification performed.**

- The existing `tests/test_project.py` suite ran through Python's `unittest` discovery: **3 tests passed, 0 failures/errors**. It checks registration/login, random salts and saved-data requirements.
- Runtime: Python 3.12.10; pandas 2.3.3, requests 2.34.2, bcrypt 5.0.0. These satisfy the current requirements. Streamlit, OpenAI and pytest are absent from this virtual environment; they are not needed by the current unittest suite.
- In-memory probes verified normal data cleaning and handled timeout/HTTP/JSON errors, and reproduced the failures below.
- Git was initially clean: two Week 8/9 commits dated 18 November 2026; no later-week commits. Local `main` matches cached `origin/main`. Live remote state was not verified.
- Ignore rules cover accounts, the application database, environment secrets, Streamlit secrets and the virtual environment. Those private paths do not occur in the available commit histories.
- No live API/UI/AI/deployment or notebook/loader execution. The CSV snapshot ends on 18 November; fresh fetching remains unverified.

To repeat the existing tests from the main project:

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```

**Incorrect or failing behavior.**

| Finding | Evidence and consequence |
|---|---|
| API cleaning assumes a complete, nonempty response | `fetch_data.py:46–61`: empty `features` produces an unhandled `KeyError`; a coordinate list missing depth produces an unhandled `IndexError`. Reproduced with synthetic records. These conditions are outside the existing tests. |
| Account-file corruption crashes authentication | `auth.py:36,67,69` and `is_valid_hash`: a blank/malformed line or invalid stored bcrypt value raises an unhandled `ValueError`. Reproduced with mocked file contents. The actual account file is structurally valid. This is an inherited robustness limitation, also mentioned in the Week 9 lab's troubleshooting. |
| Week 8 lab setup is currently broken | `../LAB/W08_Lab.ipynb`, cell 2, line 12: `IndentationError` after a stray inline string on the preceding `if` line. Cell 4 has a saved consequent `NameError`. This is a learning notebook fault, separate from the working main scripts. |
| Other saved notebook errors remain | `../02 - Reading Files from the Web/W08T02_walkthrough.ipynb`, cells 36 and 41, contain saved `KeyError` and `FileNotFoundError` outputs. Source compiles; runtime state was not recreated. Exercise placeholders remain. |
| System Python launch commands fail here | Bare `python` resolves to an unusable WindowsApps alias; `py` reports no installed interpreter. The existing project's explicit `.venv\Scripts\python.exe` works. The README's initial setup command therefore fails here. |

Passing three tests does not establish end-to-end readiness: they do not exercise live fetching, CSV saving, database migration, UI, permissions or AI.

**Coursework versus demonstrations.**

- Every weekly `DEMO/project/` is the lecturer's example. Its Week 10–12 database modules are identical and **not present in your coursework**.
- The only existing SQLite file is `Week 10 - SQL, Properly/DEMO/project/DATA/app.db`. It was opened with a read-only immutable URI: integrity check passed; 500 records and an empty users table. It is demo evidence only.
- `LAB/`, topic walkthroughs, `examples/`, concept slides, HTML/PDF materials and the standalone `CST1510_CW2.ipynb` are teaching/practice material. The standalone notebook is a Week 9 lab copy; teaching notebooks are explicitly excluded from submission.
- Some examples delete or recreate practice files, and demo loaders replace tables. They were inspected, not executed against existing data.

**Assessment requirements supported by the local materials.**

The labs describe one `CST1510_CW2` GitHub repository containing source, `DATA/raw.csv`, appropriate ignore rules and a history of weekly development. Required lab progression: fetched/cleaned data → bcrypt authentication → SQLite users/records and safe queries → protected Streamlit app. Final documentation should explain the dataset, installation, loading and launch. Week 11 additionally asks for a Data-page widget and a dashboard adaptation answering a dataset-specific question.

Do not submit account files, databases containing credentials, real secrets or virtual environments. Local account/database files can exist while remaining ignored.

Automated tests and cloud deployment are explicitly optional in Week 12; running locally is sufficient under that lab. Week 8 regex and classes are optional extras; plain functions satisfy its project approach. The saved Week 12 course page labels intelligence **optional**, and its walkthrough describes optional AI, although the lab includes building Ask AI. The final checklist accepts missing-key instructions. AI's graded status, marks, deadline and any extra report/video requirements cannot be certified without the formal brief.

**Next implementation, in order — not started by this audit.**

1. Build Week 10 in the main project: `app_model/__init__.py`, `db.py`, `schema.py`, `users.py`, `records.py`, and `load_data.py`. Migrate accounts, load CSV, implement safe user/record operations and validate column names. Verify temporary-database tests before real migration; retire Week 9 storage only after migration succeeds.
2. Build Week 11 login/session handling and protected Data, Dashboard and Manage pages, including the dataset-specific exercises.
3. Address the demonstrated robustness gaps; update requirements and README; verify the full workflow with temporary data and a fresh test account. Add regression tests where useful.
4. Obtain the formal assessment brief to settle the unresolved requirements. Add AI if chosen/required, with secret protection and graceful missing-key/error handling. Hosting is optional.

When adapting demos: preserve your existing 72-byte bcrypt checks (the database demo raises `ValueError` for oversized inputs under installed bcrypt 5); use the `role` schema required by the Week 10 lab/demo and Week 11 rather than the SQL Basics recap's inconsistent `created` field; remember `to_sql(if_exists="replace")` discards record edits on reload. Also, SQLite's connection context manager commits/rolls back but does not close the connection; an in-memory check confirmed this despite contrary teaching wording.

Primary instruction references: [Week 8 lab](../LAB/W08_Lab.ipynb), [Week 9 lab](<../../Week 09 - Hashing and Auth/LAB/W09_Lab.ipynb>), [Week 10 lab](<../../Week 10 - SQL, Properly/LAB/W10_Lab.ipynb>), [Week 11 lab](<../../Week 11 - Streamlit Dashboard/LAB/W11_Lab.ipynb>), [Week 12 lab](<../../Week 12 - Intelligence and Deployment/LAB/W12_Lab.ipynb>), and [saved Week 12 course page](../../view.htm).

**Audit boundary:** only this report was added. Before/after content comparison found existing files unchanged (virtual-environment internals excluded). No implementation, installation, commit, push or external service call. Tests used disposable fixtures; probes used memory/mocks. No credentials or private account contents appear in this report.
