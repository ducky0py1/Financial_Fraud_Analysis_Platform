"""Shared connections for the Streamlit app (created once per server process)."""

from __future__ import annotations

import streamlit as st

from config import load_settings
from graph.client import get_driver
from mongo.client import get_database


@st.cache_resource
def settings():
    return load_settings()


@st.cache_resource
def database():
    return get_database(settings())


@st.cache_resource
def driver():
    return get_driver(settings())


def neo4j_database() -> str:
    return settings().neo4j_database


def current_user() -> dict | None:
    return st.session_state.get("user")
