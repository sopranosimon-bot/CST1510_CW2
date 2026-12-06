"""Small, per-user session helpers for protected Streamlit content."""

import streamlit as st


def init_session():
    """Set defaults once; preserve authenticated state during ordinary reruns."""
    if "authenticated" not in st.session_state:
        st.session_state["authenticated"] = False
    if "username" not in st.session_state:
        st.session_state["username"] = ""


def require_login():
    """Stop the current page before it displays any protected content."""
    init_session()
    if st.session_state["authenticated"] is not True:
        st.info("Please log in to continue.")
        st.stop()
