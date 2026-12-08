"""Read-only metrics and charts for the application's stored earthquake records."""

import math
import sqlite3
from collections import Counter
from contextlib import closing

import pandas as pd
import streamlit as st

from app_model.analysis import EarthquakeAnalysis
from app_model.db import database_path
from app_model.records import COLUMNS, get_earthquakes, records_table_exists
from app_model.session import require_login


def magnitude_distribution(table):
    """Count occupied unit bands [lower, lower + 1), in numerical order."""
    counts = Counter(math.floor(magnitude) for magnitude in table["mag"])
    return pd.DataFrame(
        [(f"{lower} <= M < {lower + 1}", counts[lower]) for lower in sorted(counts)],
        columns=["Magnitude band", "Earthquakes"],
    )


def show_dashboard():
    require_login()
    st.subheader("Dashboard")
    st.markdown(
        "These charts describe earthquake records stored in this application, "
        "including saved edits."
    )
    try:
        path = database_path().resolve()
        if not path.is_file():
            raise FileNotFoundError("The configured database file is missing.")
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=10)) as conn:
            if not records_table_exists(conn):
                st.error("The earthquake records table is missing. Complete database setup first.")
                return
            earthquakes = get_earthquakes(conn)
    except FileNotFoundError:
        st.error("The earthquake database is missing. Check its setup and try again.")
        return
    except (OSError, sqlite3.Error, pd.errors.DatabaseError):
        st.error("Earthquake data could not be read. Check the database and try again.")
        return
    except (ValueError, KeyError):
        st.error("Some earthquake records are invalid. Check the data and try again.")
        return

    render_dashboard_data(earthquakes)


def render_dashboard_data(earthquakes):
    """Render supplied records only; callers own access control and database reads."""
    threshold = st.number_input(
        "Minimum magnitude", value=2.5, step=0.1, key="dashboard_minimum_magnitude",
    )
    if threshold is None:
        st.info("Enter a minimum magnitude to calculate the dashboard.")
        return
    analysis = EarthquakeAnalysis(earthquakes)
    filtered = analysis.filter_magnitude(threshold)
    stats = filtered.statistics()
    table = pd.DataFrame(filtered.to_records(), columns=COLUMNS)

    st.caption(f"Total stored earthquake records: {len(earthquakes)}")
    count, largest, depth = st.columns(3)
    count.metric("Earthquakes shown", stats["count"])
    largest.metric("Largest magnitude", "-" if stats["max_magnitude"] is None
                   else float(stats["max_magnitude"]))
    depth.metric("Median depth (km)", "-" if stats["median_depth_km"] is None
                 else float(stats["median_depth_km"]))
    if table.empty:
        st.info("No earthquake records are available." if not earthquakes
                else "No earthquakes meet the selected threshold.")
        return

    st.subheader("Magnitude distribution")
    st.caption("One-unit bands include their lower edge and exclude their upper edge. "
               "Only occupied bands are shown.")
    st.bar_chart(
        magnitude_distribution(table), x="Magnitude band", y="Earthquakes",
        x_label="Magnitude band", y_label="Number of earthquakes", sort=False,
        alt="Earthquake counts by magnitude band for the filtered stored records.",
    )

    st.subheader("Depth versus magnitude")
    scatter = table[["depth_km", "mag"]].rename(
        columns={"depth_km": "Depth (km)", "mag": "Magnitude"},
    )
    st.scatter_chart(
        scatter, x="Depth (km)", y="Magnitude", x_label="Depth (km)", y_label="Magnitude",
        alt="Depth versus magnitude, one point per filtered stored earthquake.",
    )
