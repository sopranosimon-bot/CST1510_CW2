"""Week 10: validated access to the seven-column earthquake records table."""

import math

import pandas as pd

from app_model.schema import create_record_table
from earthquake import Earthquake

TABLE = "records"
COLUMNS = ["time", "place", "mag", "mag_type", "depth_km", "significance", "tsunami"]
NUMBER_COLUMNS = ["mag", "depth_km", "significance", "tsunami"]


def records_table_exists(conn):
    return conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (TABLE,)
    ).fetchone() is not None


def validate_record(values, partial=False):
    """Validate before SQL: SQLite alone does not enforce numeric input types."""
    if not values or set(values) - set(COLUMNS):
        raise ValueError("Use the seven earthquake columns only.")
    if not partial and set(values) != set(COLUMNS):
        raise ValueError("All seven earthquake fields are required.")
    cleaned = {}
    for column, value in values.items():
        if column in NUMBER_COLUMNS:
            try:
                number = float(value)
            except (TypeError, ValueError, OverflowError):
                raise ValueError(f"{column} must be a finite number.") from None
            if not math.isfinite(number):
                raise ValueError(f"{column} must be a finite number.")
            if column in ("significance", "tsunami"):
                if not number.is_integer() or number < 0:
                    raise ValueError(f"{column} must be a non-negative whole number.")
                number = int(number)
            if column == "tsunami" and number not in (0, 1):
                raise ValueError("tsunami must be 0 or 1.")
            cleaned[column] = number
        elif column == "time":
            if not isinstance(value, str) or not value.strip():
                raise ValueError("time must be a valid date and time.")
            timestamp = pd.to_datetime(value, errors="coerce", utc=True)
            if pd.isna(timestamp):
                raise ValueError("time must be a valid date and time.")
            cleaned[column] = timestamp.strftime("%Y-%m-%d %H:%M:%S")
        else:
            if not isinstance(value, str) or not value.strip() or "\x00" in value:
                raise ValueError(f"{column} must contain text.")
            cleaned[column] = value.strip()
    return cleaned


def load_csv(conn, csv_path):
    """Explicitly REPLACE record contents, preserving the users table.

    This has the lecturer's replacement semantics, but validates first and uses
    one DELETE/INSERT transaction instead of dropping the table with to_sql.
    Use only for explicit local import or an unpublished new cloud-demo DB,
    never to reset an existing database during an application rerun.
    """
    df = pd.read_csv(csv_path)
    if list(df.columns) != COLUMNS:
        raise ValueError("CSV must contain the seven expected columns in their original order.")
    if df.empty:
        raise ValueError("An empty CSV cannot replace the records.")
    rows = [validate_record(row) for row in df.to_dict("records")]
    with conn:
        create_record_table(conn)
        conn.execute("DELETE FROM records")
        conn.executemany(
            """INSERT INTO records
               (time, place, mag, mag_type, depth_km, significance, tsunami)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            [tuple(row[column] for column in COLUMNS) for row in rows],
        )
    return len(rows)


def get_columns(conn):
    if not records_table_exists(conn):
        return COLUMNS.copy()
    return [column[0] for column in conn.execute("SELECT * FROM records LIMIT 0").description]


def get_all_records(conn):
    if not records_table_exists(conn):
        return pd.DataFrame(columns=["row_id", *COLUMNS])
    return pd.read_sql("SELECT rowid AS row_id, * FROM records ORDER BY rowid", conn)


def get_earthquakes(conn):
    """Read validated objects without writing or owning the caller's connection."""
    rows = get_all_records(conn)[COLUMNS].to_dict("records")
    earthquakes = []
    for row in rows:
        values = validate_record(row)
        earthquakes.append(Earthquake(
            time=values["time"],
            place=values["place"],
            mag=values["mag"],
            mag_type=values["mag_type"],
            depth_km=values["depth_km"],
            significance=values["significance"],
            tsunami=values["tsunami"],
        ))
    return earthquakes


def count_records(conn):
    if not records_table_exists(conn):
        return 0
    return conn.execute("SELECT COUNT(*) FROM records").fetchone()[0]


def _check_column(conn, column):
    if column not in COLUMNS or column not in get_columns(conn):
        raise ValueError("Unknown earthquake column.")


def search_records(conn, column, text):
    _check_column(conn, column)
    if not records_table_exists(conn):
        return get_all_records(conn)
    # Column is allowlisted; search text is bound as a value, never SQL.
    # Escape LIKE wildcards so entering % or _ searches for that literal text.
    text = str(text).replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return pd.read_sql(
        f'SELECT rowid AS row_id, * FROM records WHERE "{column}" LIKE ? ESCAPE \'\\\' ORDER BY rowid',
        conn, params=(f"%{text}%",),
    )


def add_record(conn, values):
    values = validate_record(values)
    with conn:
        create_record_table(conn)
        cursor = conn.execute(
            """INSERT INTO records
               (time, place, mag, mag_type, depth_km, significance, tsunami)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            tuple(values[column] for column in COLUMNS),
        )
    return cursor.lastrowid


def update_record(conn, row_id, column, value):
    _check_column(conn, column)
    value = validate_record({column: value}, partial=True)[column]
    if not records_table_exists(conn):
        return 0
    with conn:
        cursor = conn.execute(
            f'UPDATE records SET "{column}" = ? WHERE rowid = ?', (value, row_id)
        )
    return cursor.rowcount


def delete_record(conn, row_id):
    if not records_table_exists(conn):
        return 0
    with conn:
        cursor = conn.execute("DELETE FROM records WHERE rowid = ?", (row_id,))
    return cursor.rowcount
