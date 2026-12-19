"""Alert detail in the style of design E: the suspicious path drawn dot by dot (SCRUM-49)."""

from __future__ import annotations

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from app import data, network, queries, theme

ROLE_COLORS = {"origin": "#6b9bff", "mule": "#ffcc33", "final": "#ff8a5c", "device": "#2dd4bf", "merchant": "#a78bfa"}


def _node(role: str, entity: str, meta: str, color: str, device: str = "") -> str:
    dev = f'<div class="dev">⌁ {theme.esc(device)}</div>' if device else ""
    return (f'<div class="node"><div class="role">{theme.esc(role)}</div>'
            f'<div class="circle" style="background:{color};box-shadow:0 0 0 2px {color}"></div>'
            f'<div class="id">{theme.esc(entity)}</div><div class="meta">{theme.esc(meta)}</div>{dev}</div>')


def _link(amount: float, tx_id: str, when) -> str:
    return (f'<div class="link"><div class="amt">{amount:,.2f} MAD</div>'
            f'<div class="line"><b></b><i></i><em></em></div>'
            f'<div class="tx">{theme.esc(tx_id)} · {when:%d %b %H:%M}</div></div>')


def chain_html(alert: dict, txs: list[dict]) -> str:
    """R3: ORIGIN -> MULE 1 -> ... -> FINAL, one link per transfer."""
    path = alert["details"]["path"]
    by_sender = {t["sender_account"]: t for t in txs}
    parts = []
    for i, account in enumerate(path):
        role = "Origin" if i == 0 else "Final" if i == len(path) - 1 else f"Mule {i}"
        color = ROLE_COLORS["origin" if i == 0 else "final" if i == len(path) - 1 else "mule"]
        sent = by_sender.get(account)
        city = sent["location"] if sent else next((t["location"] for t in txs if t.get("receiver_account") == account), "")
        parts.append(_node(role, account, city or "", color, sent["device_id"] if sent else ""))
        if sent and i < len(path) - 1:
            parts.append(_link(sent["amount"], sent["transaction_id"], sent["timestamp"]))
    return '<div class="chain">' + "".join(parts) + "</div>"


def star_html(alert: dict, txs: list[dict]) -> str:
    """R1 (accounts -> one device) and R2 (senders -> one beneficiary): each account linked to the hub."""
    if alert["rule"] == "R1":
        hub, hub_role, hub_color = alert["entities"]["devices"][0], "Shared device", ROLE_COLORS["device"]
    else:
        hub, hub_role, hub_color = alert["entities"]["beneficiaries"][0], "Beneficiary", ROLE_COLORS["final"]
    rows = []
    for t in txs:
        rows.append(f'<div style="display:flex;align-items:flex-start">'
                    f'{_node("Account", t["sender_account"], t.get("location") or "", ROLE_COLORS["origin"])}'
                    f'{_link(t["amount"], t["transaction_id"], t["timestamp"])}'
                    f'{_node(hub_role, hub, "", hub_color)}</div>')
    return "".join(rows)


def render(alert: dict) -> None:
    db = data.database()
    txs = queries.transactions(db, alert["entities"].get("transactions", []))
    label, color, _ = theme.PRIORITY_STYLE[alert["priority"]]
    start, end = queries.window_text(alert)
    window = f"{start:%d %b %Y %H:%M} → {end:%d %b %H:%M}" if start else ""

    with st.container(key="dark_detail"):
        st.markdown(f'<p class="card-title" style="color:#fff">{alert["alert_id"]} · '
                    f'{theme.RULE_NAMES[alert["rule"]]} {theme.badge(alert["priority"])}</p>'
                    f'<p class="card-sub" style="color:#9fb0d0">{alert["rule"]} · {window} · detected '
                    f'{alert.get("times_detected", 1)}× (first in {alert["run_id"]})</p>', unsafe_allow_html=True)
        if alert["rule"] == "R3" and "path" in alert.get("details", {}):
            st.markdown(chain_html(alert, txs), unsafe_allow_html=True)
        else:
            st.markdown(star_html(alert, txs), unsafe_allow_html=True)

    st.write("")
    why, middle, ents = st.columns([1.3, 1.2, 1])
    with why:
        with st.container(key="card_why"):
            st.markdown('<p class="card-title">Why this alert</p>'
                        f'<p class="why">{theme.esc(alert["description"])}</p>', unsafe_allow_html=True)
            d = alert.get("details", {})
            facts = [f"Threshold: {d['threshold']}" if "threshold" in d else "",
                     f"Total: {theme.money(d['total_amount'])}" if "total_amount" in d else ""]
            st.markdown(f'<p class="card-sub">{" · ".join(f for f in facts if f)}</p>', unsafe_allow_html=True)
    with middle:
        with st.container(key="card_hops"):
            if alert["rule"] == "R3" and "amounts" in alert.get("details", {}):
                amounts = alert["details"]["amounts"]
                st.markdown('<p class="card-title">Amount kept at each hop</p>'
                            '<p class="card-sub">What each account sends on, compared with the first transfer</p>',
                            unsafe_allow_html=True)
                top = max(amounts)
                rows = "".join(f'<div class="hop"><span>Hop {i}</span><span class="bar"><i style="width:{a / top * 100:.0f}%">'
                               f'</i></span><span class="v">{a:,.0f}</span></div>' for i, a in enumerate(amounts, 1))
                st.markdown(rows, unsafe_allow_html=True)
            else:
                st.markdown('<p class="card-title">Amount per operation</p>'
                            '<p class="card-sub">Each operation inside the alert</p>', unsafe_allow_html=True)
                top = max((t["amount"] for t in txs), default=1)
                rows = "".join(f'<div class="hop"><span>{t["transaction_id"][3:]}</span><span class="bar"><i style="width:'
                               f'{t["amount"] / top * 100:.0f}%"></i></span><span class="v">{t["amount"]:,.0f}</span></div>'
                               for t in txs)
                st.markdown(rows, unsafe_allow_html=True)
    with ents:
        with st.container(key="card_entities"):
            st.markdown('<p class="card-title">Entities involved</p>', unsafe_allow_html=True)
            for key, title in (("accounts", "Accounts"), ("devices", "Devices"),
                               ("beneficiaries", "Beneficiaries"), ("transactions", "Transactions")):
                values = alert["entities"].get(key, [])
                if values:
                    chips = "".join(f"<span>{theme.esc(v)}</span>" for v in values)
                    st.markdown(f'<div class="card-sub" style="margin:0">{title} ({len(values)})</div>'
                                f'<div class="ent">{chips}</div>', unsafe_allow_html=True)

    st.write("")
    graph_col, table_col = st.columns([1.1, 1])
    with graph_col:
        with st.container(key="dark_subgraph"):
            st.markdown('<p class="card-title" style="color:#fff">Alert graph</p>'
                        '<p class="card-sub" style="color:#9fb0d0">From Neo4j: only the transactions of this alert</p>',
                        unsafe_allow_html=True)
            sub = queries.network(data.driver(), data.neo4j_database(), [t["transaction_id"] for t in txs])
            flagged = {e: alert["priority"] for k in ("accounts", "devices", "beneficiaries")
                       for e in alert["entities"].get(k, [])}
            components.html(network.build_html(sub, flagged, {t["transaction_id"] for t in txs}, height=320,
                                               labels=True), height=330)
    with table_col:
        with st.container(key="card_txs"):
            st.markdown('<p class="card-title">Transactions</p>', unsafe_allow_html=True)
            frame = pd.DataFrame(txs)
            if not frame.empty:
                cols = [c for c in ("transaction_id", "timestamp", "sender_account", "receiver_account",
                                    "beneficiary_id", "device_id", "amount", "status", "location") if c in frame]
                st.dataframe(frame[cols], hide_index=True, use_container_width=True,
                             column_config={"amount": st.column_config.NumberColumn("amount (MAD)", format="%.2f"),
                                            "timestamp": st.column_config.DatetimeColumn(format="DD MMM HH:mm")})
