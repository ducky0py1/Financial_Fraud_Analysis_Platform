"""Analysis history (SCRUM-50): every run is kept, and a new one can be launched."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from app import data, queries, theme
from app.views.common import run_analysis_button, show_last_summary
from app.views.login import require

require("analyses")
show_last_summary()
db = data.database()
left, right = st.columns([4, 1], vertical_alignment="bottom")
with left:
    theme.header("Monitoring › Analyses", "Analysis history")
with right:
    run_analysis_button("run_history")
st.write("")

runs = queries.runs(db)


def _thresholds(t: dict | None) -> str:
    if not t:
        return ""
    return (f"R1 {t['r1_min_accounts']}/{t['r1_window_days']}d · R2 {t['r2_min_senders']}/{t['r2_window_hours']}h · "
            f"R3 {t['r3_min_transfers']}/{t['r3_window_hours']}h")

with st.container(key="card_runs"):
    st.markdown(f'<p class="card-title">{len(runs)} analyses</p>'
                '<p class="card-sub">An alert found again in a later analysis is not duplicated: '
                'its counter goes up instead.</p>', unsafe_allow_html=True)
    if not runs:
        st.info("No analysis yet.")
    else:
        rows = []
        for r in runs:
            per_rule = r.get("alerts_per_rule", {})
            duration = None
            if r.get("finished_at"):
                duration = (r["finished_at"] - r["started_at"]).total_seconds()
            rows.append({"Run": r["run_id"], "Started": r["started_at"], "By": r.get("triggered_by", ""),
                         "Status": r["status"], "Duration (s)": duration,
                         "Transactions": r.get("transactions_examined"), "Alerts": r.get("alerts_count", 0),
                         "New": r.get("new_alerts", 0), "Seen before": r.get("repeated_alerts", 0),
                         "R1": per_rule.get("R1", 0), "R2": per_rule.get("R2", 0), "R3": per_rule.get("R3", 0),
                         "Thresholds": _thresholds(r.get("thresholds")),
                         "Errors": "; ".join(r.get("errors", []))})
        st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True,
                     column_config={"Started": st.column_config.DatetimeColumn(format="DD MMM YYYY HH:mm:ss"),
                                    "Duration (s)": st.column_config.NumberColumn(format="%.2f")})
