"""Public, read-only Streamlit entrypoint. Normal local use remains main.py."""

import sqlite3

import pandas as pd
import streamlit as st

from app_model.demo import get_demo_earthquakes
from app_view.dashboard import render_dashboard_data
from app_view.explore import render_earthquakes

st.set_page_config(page_title="CST1510 public earthquake demo")
st.title("CST1510 Earthquake Explorer — public demo")
st.warning(
    "Cloud-demo storage is temporary and may disappear on restart. Any demo "
    "accounts or edits would also be temporary. Registration and record changes "
    "are disabled in this public read-only demo; no password is needed."
)
st.markdown(
    "Explore the saved USGS catalogue study of the Turkey–Syria region, February "
    "2023 UTC, magnitude 4.0 or greater. These are historical catalogue records, "
    "not live data or a complete record of every earthquake."
)

try:
    earthquakes = get_demo_earthquakes()
except (OSError, sqlite3.Error, pd.errors.DatabaseError, ValueError, KeyError, TypeError):
    st.error("The demo data could not be prepared or read. Please contact the demo maintainer.")
    st.stop()

# No authentication bypass, registration callback, management view or mode toggle.
view = st.radio("View", ["Explore earthquakes", "Dashboard"],
                key="cloud_demo_view", horizontal=True)
if view == "Dashboard":
    st.subheader("Dashboard")
    st.markdown("These charts describe the public earthquake records in this demo.")
    render_dashboard_data(earthquakes)
else:
    render_earthquakes(earthquakes)
