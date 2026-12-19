"""Alerts page (SCRUM-48): combinable filters by rule, period and priority, then the alert detail."""

from __future__ import annotations

from datetime import datetime, time

import pandas as pd
import streamlit as st

from app import data, queries, theme
from app.views import alert_detail
from app.views.common import export_pdf_button, show_last_summary
from app.views.login import require

require("alerts")
show_last_summary()
db = data.database()
head, button = st.columns([5, 1], vertical_alignment="bottom")
with head:
    theme.header("Monitoring › Alerts", "Alerts")
st.write("")

stats = queries.overview(db)
with st.container(key="card_filters"):
    f1, f2, f3 = st.columns([1.3, 1.3, 1.2])
    rules = f1.multiselect("Rule", ["R1", "R2", "R3"], format_func=lambda r: f"{r} · {theme.RULE_NAMES[r]}",
                           placeholder="All rules")
    priorities = f2.multiselect("Priority", ["high", "medium", "low"],
                                format_func=lambda p: theme.PRIORITY_STYLE[p][0], placeholder="All priorities")
    period = None
    if stats["first"]:
        period = f3.date_input("Period of the suspicious activity", value=(stats["first"].date(), stats["last"].date()),
                               min_value=stats["first"].date(), max_value=stats["last"].date(), format="DD/MM/YYYY")

start = end = None
if isinstance(period, tuple) and len(period) == 2:
    start, end = datetime.combine(period[0], time.min), datetime.combine(period[1], time.max)
alerts = queries.list_alerts(db, rules or None, priorities or None, start, end)
with button:
    export_pdf_button("pdf_alerts", rules or None, priorities or None, start, end)

st.write("")
with st.container(key="card_list"):
    st.markdown(f'<p class="card-title">{len(alerts)} alert{"s" if len(alerts) != 1 else ""}</p>'
                '<p class="card-sub">Select a row to open its detail</p>', unsafe_allow_html=True)
    rows = []
    for a in alerts:
        s, _ = queries.window_text(a)
        rows.append({"Alert": a["alert_id"], "Priority": theme.PRIORITY_STYLE[a["priority"]][0],
                     "Rule": f'{a["rule"]} · {theme.RULE_NAMES[a["rule"]]}', "Starts": s,
                     "Accounts": len(a["entities"].get("accounts", [])),
                     "Transactions": len(a["entities"].get("transactions", [])),
                     "Seen": a.get("times_detected", 1), "Description": a["description"]})
    frame = pd.DataFrame(rows)
    selected = None
    if frame.empty:
        st.info("No alert matches these filters.")
    else:
        event = st.dataframe(frame, hide_index=True, use_container_width=True, on_select="rerun",
                             selection_mode="single-row", key="alert_table", height=min(36 * len(frame) + 40, 640),
                             column_config={"Starts": st.column_config.DatetimeColumn(format="DD MMM YYYY HH:mm"),
                                            "Description": st.column_config.TextColumn(width="large")})
        chosen = event.selection.rows if event and event.selection else []
        if chosen:
            selected = alerts[chosen[0]]

if selected is not None:
    st.write("")
    alert_detail.render(selected)
