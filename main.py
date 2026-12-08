"""Account registration, a protected explorer, record management and dashboard."""

import sqlite3
from contextlib import ExitStack, closing

import pandas as pd
import streamlit as st

from app_model.analysis import EarthquakeAnalysis
from app_model.db import database_path
from app_model.records import COLUMNS, get_earthquakes, records_table_exists
from app_model.session import init_session, require_login
from app_model.users import login_user, register_user
from app_view.dashboard import show_dashboard
from app_view.manage import clear_management_state, show_management


def open_read_only_database():
    """Open only an existing database; the caller owns and closes the connection."""
    path = database_path().resolve()
    if not path.is_file():
        raise FileNotFoundError("The configured database file is missing.")
    return sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=10)


def submit_login(connections):
    """Process submission before rebuilding widgets; share this run's connection."""
    username = st.session_state.get("login_username", "").strip()
    password = st.session_state.get("login_password", "")
    # Reset the submitted password before creating any input widgets this run.
    st.session_state["login_password"] = ""
    st.session_state["authenticated"] = False
    st.session_state["username"] = ""

    if not username or not password:
        st.error("Enter both your username and password.")
        return

    try:
        conn = connections.enter_context(closing(open_read_only_database()))
        ok, message = login_user(conn, username, password)
    except FileNotFoundError:
        st.error("The account database is missing. Complete database setup before logging in.")
        return
    except (OSError, sqlite3.Error):
        st.error("The account database is unavailable. Check its setup and try again.")
        return

    if ok is True:
        st.session_state["authenticated"] = True
        st.session_state["username"] = username
    else:
        st.error(message)
    return conn


def submit_registration():
    """Handle only form submission; own a short-lived existing-file connection."""
    username = st.session_state.get("register_username", "")
    password = st.session_state.get("register_password", "")
    confirmation = st.session_state.get("register_confirm_password", "")
    # A submit callback runs before widgets are rebuilt, so clearing is supported.
    st.session_state["register_password"] = ""
    st.session_state["register_confirm_password"] = ""

    if password != confirmation:
        st.error("Passwords do not match. Enter the same password in both fields.")
        return

    try:
        path = database_path().resolve()
        if not path.is_file():
            raise FileNotFoundError("The configured database file is missing.")
        with closing(sqlite3.connect(path.as_uri() + "?mode=rw", uri=True, timeout=10)) as conn:
            ok, message = register_user(conn, username, password)
    except FileNotFoundError:
        st.error("The account database is missing. Complete database setup before registering.")
        return
    except (OSError, sqlite3.Error):
        st.error("The account database is unavailable. Check its setup and try again.")
        return

    if ok is True:
        st.success(message)
    else:
        st.error(message)


def logout():
    """Clear identity and old form inputs before the automatic page rerun."""
    st.session_state["authenticated"] = False
    st.session_state["username"] = ""
    st.session_state.pop("login_username", None)
    st.session_state.pop("login_password", None)
    clear_management_state()
    st.session_state.pop("app_view", None)


def show_earthquakes(connections, conn=None):
    """Load fresh objects and render a view derived only from the current results."""
    require_login()
    try:
        if conn is None:
            conn = connections.enter_context(closing(open_read_only_database()))
        if not records_table_exists(conn):
            st.error("The earthquake records table is missing. Complete database setup first.")
            return
        earthquakes = get_earthquakes(conn)
    except FileNotFoundError:
        st.error("The earthquake database is missing. Check the database setup and try again.")
        return
    except (OSError, sqlite3.Error, pd.errors.DatabaseError):
        st.error("Earthquake data could not be read. Check the database and try again.")
        return
    except (ValueError, KeyError):
        st.error("Some earthquake records are invalid. Check the data and try again.")
        return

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
    st.dataframe(table, hide_index=True)

    # No fixed key: changed option labels reset selection to a current option.
    selected = st.selectbox(
        "Select an earthquake",
        options=range(len(filtered)),
        format_func=lambda index: (
            f"{index + 1} | {filtered[index].time} | {filtered[index].place}"
        ),
    )
    if selected is not None:
        st.text(filtered[selected].summary())


def main():
    st.title("CST1510 Earthquake Explorer")
    init_session()

    # Own at most one connection for this page run, including the first login.
    with ExitStack() as connections:
        conn = None
        if st.session_state["authenticated"] is not True:
            if st.session_state.get("login_submit", False):
                conn = submit_login(connections)
            if st.session_state["authenticated"] is not True:
                with st.form("login_form", clear_on_submit=True):
                    st.text_input("Username", key="login_username")
                    st.text_input("Password", type="password", key="login_password")
                    st.form_submit_button("Log in", key="login_submit")

                st.subheader("Create account")
                st.markdown("Passwords must contain at least 8 characters and at most 72 UTF-8 bytes.")
                with st.form("registration_form", clear_on_submit=True):
                    st.text_input("Username", key="register_username")
                    st.text_input("Password", type="password", key="register_password")
                    st.text_input("Confirm password", type="password", key="register_confirm_password")
                    st.form_submit_button(
                        "Create account", key="register_submit", on_click=submit_registration,
                    )

        require_login()
        st.text(f"Welcome, {st.session_state['username']}!")
        st.success("You are logged in.")
        st.button("Log out", key="logout", on_click=logout)
        st.markdown(
            "**Project source study:** USGS catalogue earthquakes in the Turkey–Syria "
            "region (35–40°N, 34–41°E), February 2023 UTC, magnitude 4.0 or greater. "
            "The 6 December 2026 import contained 458 earthquakes. "
            "Saved application edits can change this working dataset. These are stored "
            "catalogue records, not live data or a complete record of every earthquake."
        )
        view = st.radio("View", ["Explore earthquakes", "Manage records", "Dashboard"],
                        key="app_view", horizontal=True, on_change=clear_management_state)
        if view == "Manage records":
            show_management()
        elif view == "Dashboard":
            show_dashboard()
        else:
            show_earthquakes(connections, conn)


if __name__ == "__main__":
    main()
