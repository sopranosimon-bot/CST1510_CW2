"""Stage the February 2023 Turkey-Syria study without replacing live data.

Run: python fetch_data.py. Legacy Week 8 transformation helpers remain available;
the study download uses strict validation instead of silently dropping rows.
"""

from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import sys
import tempfile

import pandas as pd
import requests

from app_model.records import COLUMNS, validate_record

URL = "https://earthquake.usgs.gov/fdsnws/event/1/query"
COUNT_URL = "https://earthquake.usgs.gov/fdsnws/event/1/count"
SERVICE_LIMIT = 20000
PARAMS = {
    "format": "geojson", "eventtype": "earthquake",
    "starttime": "2023-02-01T00:00:00Z", "endtime": "2023-03-01T00:00:00Z",
    "minlatitude": 35, "maxlatitude": 40,
    "minlongitude": 34, "maxlongitude": 41,
    "minmagnitude": 4.0, "orderby": "time-asc",
}
STUDY = {
    "region": "Turkey-Syria regional study",
    "start_inclusive_utc": PARAMS["starttime"],
    "end_exclusive_utc": PARAMS["endtime"],
    "latitude_degrees": [35, 40], "longitude_degrees": [34, 41],
    "minimum_magnitude_inclusive": 4.0, "event_type": "earthquake",
}
START_MS = int(datetime(2023, 2, 1, tzinfo=timezone.utc).timestamp() * 1000)
END_MS = int(datetime(2023, 3, 1, tzinfo=timezone.utc).timestamp() * 1000)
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
        response = requests.get(url, params=params, timeout=30)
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


def validate_source_event(event):
    """Validate source identity/location/time separately from general CRUD rules."""
    if not isinstance(event, dict) or event.get("type") != "Feature":
        raise ValueError("Source event must be a GeoJSON Feature.")
    event_id = event.get("id")
    if (not isinstance(event_id, str) or not event_id.strip()
            or event_id != event_id.strip() or any(ord(c) < 32 for c in event_id)):
        raise ValueError("Source event has no valid event ID.")
    props, geometry = event.get("properties"), event.get("geometry")
    if not isinstance(props, dict) or props.get("type") != "earthquake":
        raise ValueError("Source event is not an earthquake.")
    if not isinstance(geometry, dict) or geometry.get("type") != "Point":
        raise ValueError("Source event has no Point geometry.")
    coords = geometry.get("coordinates")
    try:
        valid_coords = (isinstance(coords, list) and len(coords) == 3
                        and all(type(v) in (int, float) and math.isfinite(v) for v in coords))
    except OverflowError:
        valid_coords = False
    if not valid_coords:
        raise ValueError("Source event needs finite longitude, latitude and depth.")
    longitude, latitude, depth = coords
    if not (34 <= longitude <= 41 and 35 <= latitude <= 40):
        raise ValueError("Source coordinates fall outside the study rectangle.")
    milliseconds = props.get("time")
    if type(milliseconds) is not int or not START_MS <= milliseconds <= END_MS:
        raise ValueError("Source timestamp falls outside the API's UTC interval.")
    for key in ("mag", "sig", "tsunami"):
        if type(props.get(key)) not in (int, float):
            raise ValueError(f"Source {key} must be a JSON number, not missing or text.")
    values = validate_record({
        "time": datetime.fromtimestamp(milliseconds / 1000, timezone.utc).isoformat(),
        "place": props.get("place"), "mag": props.get("mag"),
        "mag_type": props.get("magType"), "depth_km": depth,
        "significance": props.get("sig"), "tsunami": props.get("tsunami"),
    })
    if values["mag"] < 4.0:
        raise ValueError("Source magnitude is below the study minimum of 4.0.")
    return values, milliseconds == END_MS


def study_table(events):
    """Keep distinct IDs even when their seven displayed values are identical."""
    rows, ids, exported_ids, exclusions = [], [], [], []
    seen = set()
    previous_time = None
    for number, event in enumerate(events, 1):
        try:
            values, excluded = validate_source_event(event)
        except ValueError as exc:
            raise ValueError(f"Source record {number}: {exc}") from None
        event_id = event["id"]
        if event_id in seen:
            raise ValueError("Duplicate source event ID; download completeness is unresolved.")
        seen.add(event_id)
        ids.append(event_id)
        milliseconds = event["properties"]["time"]
        if previous_time is not None and milliseconds < previous_time:
            raise ValueError("Source events are not in the requested ascending time order.")
        previous_time = milliseconds
        if excluded:
            exclusions.append({"id": event_id, "time_utc": PARAMS["endtime"],
                               "reason": "API end inclusive; study end exclusive"})
        else:
            rows.append(values)
            exported_ids.append(event_id)
    if not rows:
        raise ValueError("No valid events inside the study interval; existing dataset kept.")
    return pd.DataFrame(rows, columns=COLUMNS), ids, exported_ids, exclusions


def _api_count():
    payload = get_data(COUNT_URL, PARAMS.copy())
    if not isinstance(payload, dict) or type(payload.get("count")) is not int:
        raise ValueError("The USGS count request failed or returned an invalid count.")
    if payload["count"] <= 0:
        raise ValueError("The study count is empty; existing dataset kept.")
    return payload["count"]


def download_study(page_size=SERVICE_LIMIT):
    """Fetch all pages and reconcile IDs with counts before and after download."""
    if type(page_size) is not int or not 1 <= page_size <= SERVICE_LIMIT:
        raise ValueError("Page size must be between 1 and the USGS limit of 20000.")
    before = _api_count()
    events, page_queries = [], []
    for offset in range(1, before + 1, page_size):
        query = {**PARAMS, "limit": min(page_size, before - offset + 1), "offset": offset}
        payload = get_data(URL, query)
        if (not isinstance(payload, dict) or payload.get("type") != "FeatureCollection"
                or not isinstance(payload.get("features"), list)):
            raise ValueError(f"USGS page at offset {offset} failed or was malformed.")
        features, metadata = payload["features"], payload.get("metadata")
        # Paginated USGS replies can expose limit/offset without metadata.count.
        # The independent count requests and actual page length remain mandatory.
        if (len(features) != query["limit"] or not isinstance(metadata, dict)
                or ("count" in metadata and (type(metadata["count"]) is not int
                                             or metadata["count"] != len(features)))
                or any(k in metadata and metadata[k] != query[k] for k in ("limit", "offset"))
                or ("status" in metadata and metadata["status"] != 200)):
            raise ValueError(f"USGS page at offset {offset} is incomplete or inconsistent.")
        events.extend(features)
        page_queries.append(query)
    after = _api_count()
    table, ids, exported_ids, exclusions = study_table(events)
    if not before == after == len(events) == len(ids):
        raise ValueError("USGS count and unique downloaded IDs disagree; retry the download.")
    # Store only the public source fields needed to repeat the validation.
    sources = [{
        "type": "Feature", "id": e["id"],
        "properties": {k: e["properties"][k]
                       for k in ("type", "time", "place", "mag", "magType", "sig", "tsunami")},
        "geometry": {"type": "Point", "coordinates": e["geometry"]["coordinates"]},
    } for e in events]
    manifest = {
        "manifest_version": 1, "source": "USGS Earthquake Catalog",
        "query_endpoint": URL, "count_endpoint": COUNT_URL,
        "query": PARAMS.copy(), "study": STUDY.copy(), "page_queries": page_queries,
        "retrieved_at_utc": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "counts": {"api_before": before, "api_after": after, "fetched": len(events),
                   "unique": len(ids), "exported": len(table), "boundary_excluded": len(exclusions)},
        "source_event_ids": ids, "exported_event_ids": exported_ids,
        "boundary_exclusions": exclusions, "source_events": sources,
        "columns": COLUMNS.copy(), "csv_timestamp_precision": "UTC, whole seconds",
        "provenance": "Initially a lecturer demonstration dataset; the user selected this "
                      "regional historical study and adapted the workflow with assistance.",
    }
    return table, manifest


def stage_study(data_folder=None, page_size=SERVICE_LIMIT):
    """Write a new candidate directory only after a complete, valid download."""
    table, manifest = download_study(page_size)
    csv_bytes = table.to_csv(index=False, lineterminator="\n").encode("utf-8")
    manifest["csv_sha256"] = hashlib.sha256(csv_bytes).hexdigest()
    manifest_bytes = (json.dumps(manifest, indent=2, ensure_ascii=False, allow_nan=False)
                      + "\n").encode("utf-8")
    parent = Path(data_folder) if data_folder is not None else RAW_FILE.parent
    candidates = parent / "candidates"
    candidates.mkdir(parents=True, exist_ok=True)
    candidate = Path(tempfile.mkdtemp(prefix="turkey-syria-", dir=candidates))
    (candidate / "raw.csv").write_bytes(csv_bytes)
    (candidate / "dataset_manifest.json").write_bytes(manifest_bytes)
    return candidate


def read_study_candidate(candidate):
    """Revalidate the staged CSV against its hash, source events and reconciliation."""
    candidate = Path(candidate)
    csv_bytes = (candidate / "raw.csv").read_bytes()
    manifest = json.loads((candidate / "dataset_manifest.json").read_text(encoding="utf-8"))
    if (not isinstance(manifest, dict) or manifest.get("manifest_version") != 1
            or manifest.get("query") != PARAMS or manifest.get("study") != STUDY
            or manifest.get("query_endpoint") != URL or manifest.get("count_endpoint") != COUNT_URL
            or manifest.get("columns") != COLUMNS
            or manifest.get("csv_sha256") != hashlib.sha256(csv_bytes).hexdigest()):
        raise ValueError("Candidate manifest/query/CSV checksum does not match the study.")
    retrieved = manifest.get("retrieved_at_utc")
    if not isinstance(retrieved, str) or not retrieved.endswith("Z"):
        raise ValueError("Candidate retrieval time must be an explicit UTC timestamp.")
    datetime.fromisoformat(retrieved)
    events = manifest.get("source_events")
    if not isinstance(events, list):
        raise ValueError("Candidate manifest has no source events.")
    table, ids, exported_ids, exclusions = study_table(events)
    expected_counts = {"api_before": len(ids), "api_after": len(ids), "fetched": len(ids),
                       "unique": len(ids), "exported": len(table), "boundary_excluded": len(exclusions)}
    counts = manifest.get("counts")
    if (counts != expected_counts or any(type(value) is not int for value in counts.values())
            or manifest.get("source_event_ids") != ids
            or manifest.get("exported_event_ids") != exported_ids
            or manifest.get("boundary_exclusions") != exclusions):
        raise ValueError("Candidate counts, source IDs or boundary exclusions do not reconcile.")
    offset = 1
    pages = manifest.get("page_queries")
    if not isinstance(pages, list) or not pages:
        raise ValueError("Candidate is missing its page-query provenance.")
    for page in pages:
        limit = page.get("limit") if isinstance(page, dict) else None
        if (type(limit) is not int or not 1 <= limit <= SERVICE_LIMIT
                or page != {**PARAMS, "offset": offset, "limit": limit}):
            raise ValueError("Candidate page queries do not match the study or service limit.")
        offset += limit
    if offset - 1 != len(ids):
        raise ValueError("Candidate pages do not reconcile with the downloaded IDs.")
    if table.to_csv(index=False, lineterminator="\n").encode("utf-8") != csv_bytes:
        raise ValueError("Candidate CSV does not match its validated source events.")
    return table, manifest


def main():
    # Some earthquake place names cannot be printed using Windows' default encoding.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        candidate = stage_study()
    except (OSError, ValueError) as exc:
        print(f"Study download failed: {exc}")
        return 1
    print(f"Validated candidate: {candidate}")
    print("The live CSV and database were not changed. Install explicitly with load_data.py.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
