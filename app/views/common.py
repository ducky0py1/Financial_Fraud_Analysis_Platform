"""Pieces shared by several pages."""

from __future__ import annotations

import logging

import streamlit as st

from app import data, queries
from rules.engine import run_analysis

log = logging.getLogger(__name__)


def sync_pill() -> str:
    """Green when MongoDB and Neo4j hold the same number of transactions."""
    try:
        mongo = data.database()["transactions"].count_documents({})
        graph = queries.graph_transaction_count(data.driver(), data.neo4j_database())
    except Exception as exc:  # noqa: BLE001 - shown to the user, details in the log
        log.warning("Sync check failed: %s", exc)
        return '<span class="pill warn">● Neo4j unreachable</span>'
    if mongo == graph:
        return '<span class="pill ok">● MongoDB ↔ Neo4j in sync</span>'
    return f'<span class="pill warn">● Out of sync: {mongo} in MongoDB, {graph} in Neo4j</span>'


def run_analysis_button(key: str) -> None:
    if st.button("Run analysis", key=key, type="primary", icon=":material/play_arrow:", use_container_width=True):
        user = data.current_user()
        with st.spinner("Running the three rules on the graph…"):
            summary = run_analysis(data.database(), data.driver(), database=data.neo4j_database(),
                                   triggered_by=(user.get("full_name") or user["username"]) if user else "app")
        st.session_state["last_summary"] = summary
        st.rerun()


def show_last_summary() -> None:
    summary = st.session_state.pop("last_summary", None)
    if summary is None:
        return
    if summary.status == "completed":
        st.toast(f"{summary.run_id} done: {summary.alerts_count} alerts "
                 f"({summary.new_alerts} new, {summary.repeated_alerts} seen before).", icon=":material/check_circle:")
    else:
        st.error(f"{summary.run_id} {summary.status}: " + "; ".join(summary.errors))
