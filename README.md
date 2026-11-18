# CST1510 CW2 — Earthquake data and authentication

This project implements the Week 8 and Week 9 labs using the supplied earthquake example as its starting point.

## Setup and run (Windows PowerShell)

Open this folder in VS Code, then run:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe fetch_data.py
.\.venv\Scripts\python.exe auth.py
```

## Week 8

`fetch_data.py` requests up to 500 earthquakes of magnitude 2.5 or greater from the USGS API. It flattens JSON, selects seven columns, converts timestamps, extracts depth and drops rows without magnitude. It saves `DATA/raw.csv` without a pandas index. Requests use a timeout and report network/HTTP failures.

Columns: `time`, `place`, `mag`, `mag_type`, `depth_km`, `significance`, `tsunami`. `mag` and `depth_km` are numeric; `mag_type` is a grouping category. The dataset should contain at least 50 rows after cleaning; the live row count can change.

## Week 9

`auth.py` provides a Register / Log in / Exit menu. Registration checks username validity, case-insensitive duplicates and a minimum password length of eight characters. bcrypt generates a random salt for each hash. Login verifies the supplied password with `checkpw`; hashes are not decrypted. Both registration and login return `(success, message)`.

Accounts persist in `DATA/users.txt`, created on first registration. Only usernames and password hashes are stored. This file is ignored by Git. Unknown usernames and wrong passwords produce the same failure message. No account is supplied: register your own through the menu.

The two scripts run separately at this stage. Database and dashboard integration are later weeks.

## Verification

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
git check-ignore -v DATA/users.txt
```

Tests use temporary files for accounts and do not change your real user file.

## GitHub

Create an empty GitHub repository named `CST1510_CW2`, then connect this local repository using its URL. Commit Week 8 files first and Week 9 files second. Upload source files and `DATA/raw.csv`, never `DATA/users.txt` or `.venv`. The teaching notebooks do not belong in this repository.
