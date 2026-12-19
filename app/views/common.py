"""Pieces shared by several pages."""

from __future__ import annotations

import logging

import streamlit as st

from app import data, queries
from graph.consistency import check
from rules.base import RuleSettings
from rules.engine import run_analysis

log = logging.getLogger(__name__)


def sync_pill() -> str:
    """Green when every MongoDB transaction has the same projection in Neo4j (graph/consistency.py)."""
    try:
        report = check(data.database(), data.driver(), data.neo4j_database())
    except Exception as exc:  # noqa: BLE001 - shown to the user, details in the log
        log.warning("Consistency check failed: %s", exc)
        return '<span class="pill warn">● Neo4j unreachable</span>'
    if report.ok:
        return '<span class="pill ok">● MongoDB ↔ Neo4j in sync</span>'
    return (f'<span class="pill warn" title="Run python scripts/check_consistency.py --repair">● Out of sync: '
            f'{report.summary()}</span>')


def run_analysis_button(key: str) -> None:
    if st.button("Run analysis", key=key, type="primary", icon=":material/play_arrow:", use_container_width=True):
        user = data.current_user()
        try:
            thresholds = RuleSettings.from_env()
        except ValueError as exc:
            st.error(str(exc))
            return
        with st.spinner("Running the three rules on the graph…"):
            summary = run_analysis(data.database(), data.driver(), thresholds, database=data.neo4j_database(),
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


def export_pdf_button(key: str, rules=None, priorities=None, start=None, end=None) -> None:
    """Download the PDF report; it is built only when the button is clicked, with the given filters."""
    from datetime import datetime

    from reports.pdf_report import build_pdf

    user = data.current_user() or {}
    author = user.get("full_name") or user.get("username", "app")
    run = queries.last_run(data.database())
    name = f"excellia_report_{run['run_id'] if run else 'no-run'}_{datetime.now():%Y%m%d_%H%M}.pdf"

    def make() -> bytes:
        ctx = queries.report_context(data.database(), author, rules, priorities, start, end)
        log.info("%s exported the PDF report (%d alerts)", author, len(ctx.alerts))
        return build_pdf(ctx)

    st.download_button("Export PDF", data=make, file_name=name, mime="application/pdf", key=key,
                       icon=":material/picture_as_pdf:", on_click="ignore", use_container_width=True)
