"""Render supplied public or authenticated earthquake objects; no database access."""

import pandas as pd
import streamlit as st

from app_model.analysis import EarthquakeAnalysis
from app_model.records import COLUMNS


def render_earthquakes(earthquakes):
    threshold = st.number_input("Minimum magnitude", value=2.5, step=0.1)
    if threshold is None:
        st.info("Enter a minimum magnitude to filter earthquakes.")
        return
    analysis = EarthquakeAnalysis(earthquakes)
    filtered_analysis = analysis.filter_magnitude(threshold)
    filtered = filtered_analysis.earthquakes
    st.caption(f"Showing {len(filtered)} of {len(earthquakes)} earthquakes")

    if not earthquakes:
        st.info("No earthquake records are available.")
        return
    if not filtered:
        st.info("No earthquakes meet the selected threshold.")
        return

    table = pd.DataFrame(filtered_analysis.to_records(), columns=COLUMNS)
    st.dataframe(table, hide_index=True,
                 alt="Earthquake records meeting the selected minimum magnitude.")

    # Changed option labels reset selection to a current option.
    selected = st.selectbox(
        "Select an earthquake",
        options=range(len(filtered)),
        format_func=lambda index: (
            f"{index + 1} | {filtered[index].time} | {filtered[index].place}"
        ),
    )
    if selected is not None:
        st.text(filtered[selected].summary())
