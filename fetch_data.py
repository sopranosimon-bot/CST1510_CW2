"""
fetch_data.py - Week 8: get data from an API and save it as DATA/raw.csv.

Run it:  python fetch_data.py
"""

from pathlib import Path
import sys

import pandas as pd
import requests

# ---- Settings: the only part you change for your own data ------------------

URL = "https://earthquake.usgs.gov/fdsnws/event/1/query"
PARAMS = {"format": "geojson", "minmagnitude": 2.5, "limit": 500, "orderby": "time"}
RECORDS_KEY = "features"          # the key that holds the list of records (None if the reply is already a list)

RENAME = {                        # ugly column name -> short column name
    "properties_mag": "mag",
    "properties_place": "place",
    "properties_time": "time",
    "properties_magType": "mag_type",
    "properties_sig": "significance",
    "properties_tsunami": "tsunami",
}
KEEP = ["time", "place", "mag", "mag_type", "depth_km", "significance", "tsunami"]   # the columns you want
MUST_HAVE = ["mag"]               # drop any row that is empty in these columns

RAW_FILE = Path(__file__).parent / "DATA" / "raw.csv"

# ---- The functions ------------------------------------------------------------


def get_data(url, params):
    """Ask the API for data. Returns the JSON reply, or None if something went wrong."""
    try:
        response = requests.get(url, params=params, timeout=15)
        response.raise_for_status()          # turns 404, 500 ... into an error
        return response.json()
    except (requests.RequestException, ValueError):
        print("Could not get valid JSON data from the API.")
        return None


def make_table(data, records_key):
    """Turn the JSON reply into a pandas table."""
    if records_key:
        records = data.get(records_key, []) if isinstance(data, dict) else []
    else:
        records = data
    if not isinstance(records, list):
        return pd.DataFrame()
    return pd.json_normalize([row for row in records if isinstance(row, dict)], sep="_")


def tidy_data(df):
    """Rename, keep and clean the columns."""
    if df.empty:
        return pd.DataFrame(columns=KEEP)
    df = df.rename(columns=RENAME).copy()
    coordinates = df.get("geometry_coordinates", pd.Series(index=df.index, dtype=object))
    df["depth_km"] = coordinates.map(
        lambda coords: coords[2] if isinstance(coords, (list, tuple)) and len(coords) >= 3 else None
    )
    df = df.reindex(columns=KEEP)
    times = pd.to_numeric(df["time"], errors="coerce")
    df["time"] = pd.to_datetime(times, unit="ms", errors="coerce", utc=True).dt.strftime(
        "%Y-%m-%d %H:%M:%S"
    )
    for column in ["mag", "depth_km", "significance", "tsunami"]:
        df[column] = pd.to_numeric(df[column], errors="coerce").replace(
            [float("inf"), float("-inf")], float("nan")
        )
    for column in ["place", "mag_type"]:
        df[column] = df[column].map(
            lambda value: value.strip() if isinstance(value, str) and value.strip() else None
        )
    df = df.dropna(subset=KEEP)
    df = df[(df["significance"] >= 0) & (df["significance"] % 1 == 0)
            & df["tsunami"].isin([0, 1])].copy()
    df[["significance", "tsunami"]] = df[["significance", "tsunami"]].astype(int)
    return df.reset_index(drop=True)


def save_data(df, path):
    """Save the table as a CSV file."""
    if df.empty:
        raise ValueError("No usable records; the existing CSV was kept.")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False)
    print(f"Saved {len(df)} rows to {path}")


def main():
    # Some earthquake place names cannot be printed using Windows' default encoding.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    data = get_data(URL, PARAMS)
    if data is None:
        return 1
    table = tidy_data(make_table(data, RECORDS_KEY))
    if len(table) < 50:
        print("Fewer than 50 usable records; the existing CSV was kept.")
        return 1
    save_data(table, RAW_FILE)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
