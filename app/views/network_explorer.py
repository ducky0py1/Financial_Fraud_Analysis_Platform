"""Network explorer: the neighbourhood of one account, device or merchant in Neo4j."""

from __future__ import annotations

import streamlit as st
import streamlit.components.v1 as components

from app import data, network, queries, theme
from app.views.login import require

require("network")
db = data.database()
theme.header("Monitoring › Network explorer", "Network explorer")
st.write("")

full = queries.network(data.driver(), data.neo4j_database())
flagged = queries.flagged_entities(db)
ids = sorted(n["id"] for n in full["nodes"])
first_flagged = next((i for i in ids if i in flagged["entities"]), ids[0] if ids else None)

with st.container(key="card_explore"):
    c1, c2, c3 = st.columns([1.4, 1, 1.2], vertical_alignment="bottom")
    focus = c1.selectbox("Entity", ids, index=ids.index(first_flagged) if first_flagged else 0,
                         help="An account (ACC), a device (DEV) or a merchant (BEN)")
    depth = c2.slider("Steps around it", 1, 3, 2)
    only_alerts = c3.toggle("Highlight alert links only", value=True)


def neighbourhood(graph: dict, start: str, steps: int) -> dict:
    keep = {start}
    for _ in range(steps):
        nxt = set(keep)
        for e in graph["edges"]:
            if e["source"] in keep or e["target"] in keep:
                nxt.update((e["source"], e["target"]))
        keep = nxt
    return {"nodes": [n for n in graph["nodes"] if n["id"] in keep],
            "edges": [e for e in graph["edges"] if e["source"] in keep and e["target"] in keep]}


if focus:
    sub = neighbourhood(full, focus, depth)
    st.write("")
    with st.container(key="dark_explorer"):
        alerts_here = [a for a in queries.list_alerts(db)
                       if any(focus in a["entities"].get(k, []) for k in ("accounts", "devices", "beneficiaries"))]
        st.markdown(f'<p class="card-title" style="color:#fff">{theme.esc(focus)}</p>'
                    f'<p class="card-sub" style="color:#9fb0d0">{len(sub["nodes"])} entities and {len(sub["edges"])} links '
                    f'within {depth} step{"s" if depth > 1 else ""} · in {len(alerts_here)} alert(s)</p>',
                    unsafe_allow_html=True)
        hot = flagged["transactions"] if only_alerts else {t for e in sub["edges"] for t in e["transactions"]}
        components.html(network.build_html(sub, flagged["entities"], hot, height=540, labels=len(sub["nodes"]) < 60),
                        height=550)
        st.markdown(network.legend_html(), unsafe_allow_html=True)
    if alerts_here:
        st.write("")
        with st.container(key="card_here"):
            st.markdown('<p class="card-title">Alerts on this entity</p>', unsafe_allow_html=True)
            for a in alerts_here:
                st.markdown(f'{theme.badge(a["priority"])} <b class="mono">{a["alert_id"]}</b> · '
                            f'{theme.esc(a["description"])}', unsafe_allow_html=True)
