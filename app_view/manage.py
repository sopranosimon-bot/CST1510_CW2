"""Protected forms for the shared earthquake dataset; mutations stay in the model."""

import sqlite3
from contextlib import closing

import pandas as pd
import streamlit as st

from app_model.db import database_path
from app_model.records import (
    COLUMNS, add_record, delete_record, get_all_records, records_table_exists,
    update_record,
)
from app_model.session import require_login


def clear_management_state():
    """Discard drafts and confirmation when leaving this view or logging out."""
    for key in list(st.session_state):
        if key.startswith("manage_"):
            st.session_state.pop(key, None)


def reset_selection_state():
    """Run before edit/delete widgets are rebuilt, including from callbacks."""
    st.session_state.pop("manage_edit_context", None)
    st.session_state.pop("manage_edit_value", None)
    st.session_state["manage_delete_confirm"] = False
    st.session_state.pop("manage_delete_row_id", None)


def open_existing_database(mode):
    """The caller closes the connection; neither ro nor rw creates a database."""
    path = database_path().resolve()
    if not path.is_file():
        raise FileNotFoundError("The configured database file is missing.")
    return sqlite3.connect(path.as_uri() + f"?mode={mode}", uri=True, timeout=10)


def write_record(operation, *args):
    """Close on every path; the backend owns validation and its transaction."""
    require_login()
    try:
        with closing(open_existing_database("rw")) as conn:
            if not records_table_exists(conn):
                st.error("The records table is missing. Complete database setup first.")
                return None
            return operation(conn, *args)
    except ValueError as error:
        st.error(str(error))
    except FileNotFoundError:
        st.error("The database is missing. Check its setup before saving changes.")
    except (OSError, sqlite3.Error):
        st.error("The database is unavailable. The change could not be saved.")
    return None


def submit_add():
    require_login()
    values = {column: st.session_state.get(f"manage_add_{column}") for column in COLUMNS}
    row_id = write_record(add_record, values)
    if row_id is not None:
        reset_selection_state()
        st.success(f"Added record {row_id}.")


def submit_edit(row_id, column):
    require_login()
    if (st.session_state.get("manage_row_id") != row_id
            or st.session_state.get("manage_field") != column
            or st.session_state.get("manage_edit_context") != (row_id, column)):
        reset_selection_state()
        st.warning("The selection changed. Review the current record and field before saving.")
        return
    affected = write_record(update_record, row_id, column, st.session_state.get("manage_edit_value"))
    if affected is None:
        return
    reset_selection_state()
    if affected == 0:
        st.warning(f"Record {row_id} no longer exists. Select a current record.")
    else:
        st.success(f"Updated {column} for record {row_id}.")


def submit_delete(row_id):
    require_login()
    if (st.session_state.get("manage_row_id") != row_id
            or st.session_state.get("manage_delete_row_id") != row_id):
        reset_selection_state()
        st.warning("The selection changed. Review and confirm the current record before deleting.")
        return
    if st.session_state.get("manage_delete_confirm") is not True:
        st.error(f"Confirm deletion of record {row_id} before deleting it.")
        return
    affected = write_record(delete_record, row_id)
    if affected is None:
        return
    reset_selection_state()
    if affected == 0:
        st.warning(f"Record {row_id} no longer exists. Select a current record.")
    else:
        st.success(f"Deleted record {row_id}.")


def show_management():
    require_login()
    st.subheader("Manage records")
    st.markdown("All logged-in accounts can add, edit and delete records in this shared dataset.")
    try:
        with closing(open_existing_database("ro")) as conn:
            if not records_table_exists(conn):
                st.error("The records table is missing. Complete database setup first.")
                return
            records = get_all_records(conn)[["row_id", *COLUMNS]]
    except FileNotFoundError:
        st.error("The database is missing. Check its setup before managing records.")
        return
    except (OSError, sqlite3.Error, pd.errors.DatabaseError):
        st.error("Records could not be read. Check the database and try again.")
        return
    except KeyError:
        st.error("The records table has invalid columns. Check the database setup.")
        return

    st.subheader("Add record")
    with st.form("manage_add_form", clear_on_submit=True):
        st.text_input("Time (UTC)", placeholder="YYYY-MM-DD HH:MM:SS", key="manage_add_time")
        st.text_input("Place", key="manage_add_place")
        st.number_input("Magnitude", value=0.0, step=0.1, key="manage_add_mag")
        st.text_input("Magnitude type", key="manage_add_mag_type")
        st.number_input("Depth (km)", value=0.0, step=0.1, key="manage_add_depth_km")
        st.number_input("Significance", min_value=0, value=0, step=1, key="manage_add_significance")
        st.selectbox("Tsunami flag", options=[0, 1], key="manage_add_tsunami")
        st.form_submit_button("Add record", key="manage_add_submit", on_click=submit_add)

    st.caption(f"{len(records)} records")
    st.dataframe(records, hide_index=True)
    if records.empty:
        reset_selection_state()
        st.session_state.pop("manage_row_id", None)
        st.info("No records are available. Add the first earthquake above.")
        return

    # Database IDs are the options themselves, never positions or DataFrame indices.
    by_id = {int(row["row_id"]): row for row in records.to_dict("records")}
    if st.session_state.get("manage_row_id") not in by_id:
        st.session_state["manage_row_id"] = next(iter(by_id))
        reset_selection_state()
    row_id = st.selectbox(
        "Record", options=list(by_id), key="manage_row_id", on_change=reset_selection_state,
        format_func=lambda identifier: (
            f"{identifier} | {by_id[identifier]['time']} | {by_id[identifier]['place']}"
        ),
    )
    row = by_id[row_id]
    st.markdown(f"Selected record **{row_id}**")
    st.table(pd.DataFrame([row], columns=["row_id", *COLUMNS]))

    st.subheader("Edit one field")
    column = st.selectbox("Field to edit", options=COLUMNS, key="manage_field",
                          on_change=reset_selection_state)
    if st.session_state.get("manage_edit_context") != (row_id, column):
        st.session_state["manage_edit_value"] = str(row[column])
        st.session_state["manage_edit_context"] = (row_id, column)
    st.text(f"Current {column}: {row[column]}")
    with st.form("manage_edit_form"):
        st.text_input("Replacement value", key="manage_edit_value")
        st.form_submit_button("Save field", key="manage_edit_submit",
                              on_click=submit_edit, args=(row_id, column))

    st.subheader("Delete selected record")
    st.session_state["manage_delete_row_id"] = row_id
    st.checkbox(f"I confirm deletion of record {row_id}", key="manage_delete_confirm")
    with st.form("manage_delete_form"):
        st.form_submit_button("Delete record", key="manage_delete_submit",
                              on_click=submit_delete, args=(row_id,))
