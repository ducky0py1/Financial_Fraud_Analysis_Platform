"""Overview dashboard (SCRUM-47), layout D."""

from __future__ import annotations

import altair as alt
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from app import data, network, queries, theme
from app.views.common import export_pdf_button, run_analysis_button, show_last_summary, sync_pill
from app.views.login import require

require("dashboard")
show_last_summary()
db = data.database()
stats = queries.overview(db)

left, right = st.columns([1.8, 3.4], vertical_alignment="bottom")
with left:
    theme.header("Monitoring › Overview", "Fraud overview")
with right:
    period = ""
    if stats["first"]:
        period = f'{stats["first"]:%d %b} – {stats["last"]:%d %b %Y}'
    c1, c3, c2 = st.columns([2.6, 1, 1], vertical_alignment="center")
    c1.markdown(f'<div style="display:flex;gap:8px;justify-content:flex-end;flex-wrap:wrap">'
                f'<span class="pill">▦ {period}</span>{sync_pill()}</div>', unsafe_allow_html=True)
    with c3:
        export_pdf_button("pdf_overview")
    with c2:
        run_analysis_button("run_overview")

st.write("")
k = st.columns(5)
k[0].markdown(theme.kpi("Transactions", f'{stats["transactions"]:,}',
                        f'{stats["customers"]} customers · {stats["first"] and (stats["last"] - stats["first"]).days + 1} days',
                        theme.BLUE), unsafe_allow_html=True)
k[1].markdown(theme.kpi("Volume", f'{theme.short_money(stats["volume"])} <small>MAD</small>',
                        f'{stats["amount_under_alert"]:,.0f} MAD under alert', theme.TEAL), unsafe_allow_html=True)
k[2].markdown(theme.kpi("Open alerts", str(stats["alerts"]), f'{stats["new_alerts"]} new in the last analysis',
                        theme.YELLOW), unsafe_allow_html=True)
k[3].markdown(theme.kpi("High priority", str(stats["high"]), "to review first", theme.ORANGE, theme.ORANGE),
              unsafe_allow_html=True)
k[4].markdown(theme.kpi("Accounts involved", str(stats["accounts_flagged"]), f'of {stats["accounts_total"]} accounts',
                        theme.VIOLET), unsafe_allow_html=True)
st.write("")

main, side = st.columns([2.15, 1])
with main:
    with st.container(key="dark_network"):
        st.markdown('<p class="card-title" style="color:#fff">Entity network</p>'
                    '<p class="card-sub" style="color:#9fb0d0">Each dot is an account, a device or a merchant. '
                    'Yellow links are the transactions inside an alert. Hover a dot for details.</p>',
                    unsafe_allow_html=True)
        flagged = queries.flagged_entities(db)
        graph = queries.network(data.driver(), data.neo4j_database())
        components.html(network.build_html(graph, flagged["entities"], flagged["transactions"], height=430),
                        height=440)
        st.markdown(network.legend_html(), unsafe_allow_html=True)
        alerts = queries.list_alerts(db)
        picks = []
        for rule in ("R1", "R3", "R2"):
            same = [a for a in alerts if a["rule"] == rule]
            if rule == "R3":
                same.sort(key=lambda a: -len(a["entities"].get("transactions", [])))
            if same:
                picks.append(same[0])
        if picks:
            st.write("")
            cols = st.columns(len(picks))
            for i, (col, a) in enumerate(zip(cols, picks), start=1):
                col.markdown(f'<div class="callout"><b>{i} · {theme.esc(theme.RULE_NAMES[a["rule"]])}</b> '
                             f'<span style="color:#9fb0d0">{a["alert_id"]}</span><br>'
                             f'{theme.esc(a["description"].split(". ")[0].rstrip("."))}.</div>', unsafe_allow_html=True)

with side:
    with st.container(key="card_rules"):
        st.markdown('<p class="card-title">Alerts by rule</p>'
                    '<p class="card-sub">Open alerts per detection rule</p>', unsafe_allow_html=True)
        by_rule = pd.DataFrame([{"rule": f"{r} · {theme.RULE_NAMES[r]}", "alerts": n, "code": r}
                                for r, n in stats["by_rule"].items()])
        donut = (alt.Chart(by_rule).mark_arc(innerRadius=48, outerRadius=74, stroke="#fff", strokeWidth=2)
                 .encode(theta="alerts:Q",
                         color=alt.Color("rule:N", scale=alt.Scale(domain=list(by_rule["rule"]),
                                                                   range=[theme.RULE_COLORS[c] for c in by_rule["code"]]),
                                         legend=alt.Legend(orient="right", title=None, labelFontSize=12)),
                         tooltip=["rule", "alerts"]))
        center = alt.Chart(pd.DataFrame({"t": [str(stats["alerts"])]})).mark_text(
            font="Lora", fontSize=26, fontWeight=600, color=theme.INK).encode(text="t:N")
        st.altair_chart((donut + center).properties(height=180, background="#ffffff", padding={"left": 14, "top": 6, "right": 6, "bottom": 6}).configure_view(stroke=None),
                        use_container_width=True)

    with st.container(key="card_priority"):
        st.markdown('<p class="card-title">By priority</p>', unsafe_allow_html=True)
        total = max(stats["alerts"], 1)
        segs, rows = "", ""
        for p in ("high", "medium", "low"):
            label, color, _ = theme.PRIORITY_STYLE[p]
            n = stats["by_priority"][p]
            segs += f'<i style="display:block;width:{n / total * 100:.1f}%;background:{color}"></i>'
            rows += (f'<div class="status-row"><span><i class="dot" style="background:{color}"></i> {label}</span>'
                     f'<b class="mono">{n}</b></div>')
        st.markdown(f'<div class="prio-bar">{segs}</div>{rows}', unsafe_allow_html=True)

    with st.container(key="card_lastrun"):
        run = stats["last_run"]
        st.markdown('<p class="card-title">Last analysis</p>', unsafe_allow_html=True)
        if run is None:
            st.markdown('<p class="card-sub">No analysis yet. Use Run analysis.</p>', unsafe_allow_html=True)
        else:
            when = run.get("finished_at") or run["started_at"]
            st.markdown(f'<p class="card-sub">{run["run_id"]} · {when:%d %b %Y %H:%M} · by '
                        f'{theme.esc(run.get("triggered_by", "?"))}</p>', unsafe_allow_html=True)
            per_rule = run.get("alerts_per_rule", {})
            rows = ""
            for r in ("R1", "R2", "R3"):
                ok = r in run.get("rules_executed", [])
                rows += (f'<div class="status-row"><span><i class="dot" style="background:{theme.RULE_COLORS[r]}"></i> '
                         f'{r} · {theme.RULE_NAMES[r]}</span><span>{"✓" if ok else "–"} '
                         f'<b class="mono">{per_rule.get(r, 0)}</b></span></div>')
            st.markdown(rows, unsafe_allow_html=True)

st.write("")
bottom_left, bottom_right = st.columns([1.35, 1])
with bottom_left:
    with st.container(key="card_daily"):
        st.markdown('<p class="card-title">Daily activity</p>'
                    '<p class="card-sub">Transactions per day (MongoDB $dateTrunc aggregation)</p>',
                    unsafe_allow_html=True)
        daily = pd.DataFrame(queries.daily_activity(db))
        if not daily.empty:
            daily["day"] = pd.to_datetime(daily["day"])
            area = (alt.Chart(daily).mark_area(
                line={"color": theme.BLUE, "strokeWidth": 2},
                color=alt.Gradient(gradient="linear", x1=1, x2=1, y1=1, y2=0,
                                   stops=[alt.GradientStop(color="rgba(0,49,225,0.02)", offset=0),
                                          alt.GradientStop(color="rgba(0,49,225,0.28)", offset=1)]))
                    .encode(x=alt.X("day:T", title=None, axis=alt.Axis(format="%d %b", grid=False)),
                            y=alt.Y("transactions:Q", title=None, axis=alt.Axis(gridColor="#eaeff8")),
                            tooltip=[alt.Tooltip("day:T", format="%d %b %Y"), "transactions",
                                     alt.Tooltip("amount:Q", format=",.0f", title="amount (MAD)")]))
            st.altair_chart(area.properties(height=220).configure_view(stroke=None), use_container_width=True)

with bottom_right:
    with st.container(key="card_queue"):
        st.markdown('<p class="card-title">Priority queue</p>'
                    '<p class="card-sub">Open alerts, most urgent first</p>', unsafe_allow_html=True)
        rows = '<div class="queue-row queue-head"><span>Alert</span><span>Rule</span><span>Entities</span><span>Priority</span></div>'
        for a in queries.list_alerts(db)[:7]:
            ents = a["entities"].get("devices") or a["entities"].get("beneficiaries") or a["entities"].get("accounts", [])
            ent_text = ", ".join(ents[:2]) + (f" +{len(ents) - 2}" if len(ents) > 2 else "")
            rows += (f'<div class="queue-row"><span class="mono">{a["alert_id"]}</span><span>{a["rule"]}</span>'
                     f'<span>{theme.esc(ent_text)}</span><span>{theme.badge(a["priority"])}</span></div>')
        st.markdown(rows, unsafe_allow_html=True)
        st.page_link("views/alerts.py", label="Open the alerts page", icon=":material/arrow_forward:")
