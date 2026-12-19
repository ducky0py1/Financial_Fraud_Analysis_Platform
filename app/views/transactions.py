"""Transactions (admin only, SCRUM-53..56): list, create, edit, delete and import a file.

Every change goes through TransactionService / the importer, so MongoDB stays the
source of truth and the Neo4j graph is updated at once.
"""

from __future__ import annotations

import logging
from datetime import datetime, time

import pandas as pd
import streamlit as st

from app import data, theme
from app.views.common import sync_pill
from app.views.login import require
from graph.sync import project_transactions
from mongo.importer import import_transactions, parse_content
from mongo.schema import CHANNELS, CURRENCIES, STATUSES, TRANSACTION_TYPES, TRANSACTIONS
from mongo.transactions import TransactionService, ValidationError

log = logging.getLogger(__name__)
me = require("transactions")
db = data.database()
service = TransactionService(db, data.driver(), data.neo4j_database())

left, right = st.columns([3, 1.4], vertical_alignment="bottom")
with left:
    theme.header("Administration › Transactions", "Transactions")
with right:
    st.markdown(f'<div style="text-align:right">{sync_pill()}</div>', unsafe_allow_html=True)

notice = st.session_state.pop("tx_notice", None)
if notice:
    (st.success if notice[0] == "ok" else st.warning)(notice[1])
st.write("")


def next_id() -> str:
    last = db[TRANSACTIONS].find_one({}, {"transaction_id": 1}, sort=[("transaction_id", -1)])
    number = int(last["transaction_id"][3:]) + 1 if last else 1
    return f"TRX{number:04d}"


def transaction_form(key: str, values: dict, new: bool) -> dict | None:
    """Fields of a transaction; returns the document when the form is submitted."""
    with st.form(key, border=False):
        c1, c2, c3, c4 = st.columns(4)
        tx_id = c1.text_input("Transaction id", values.get("transaction_id", ""), disabled=not new)
        kind = c2.selectbox("Type", TRANSACTION_TYPES, index=TRANSACTION_TYPES.index(values.get("transaction_type", "transfer")))
        status = c3.selectbox("Status", STATUSES, index=STATUSES.index(values.get("status", "completed")))
        channel = c4.selectbox("Channel", CHANNELS, index=CHANNELS.index(values.get("channel", "mobile")))
        c1, c2, c3, c4 = st.columns(4)
        sender = c1.text_input("Sender account", values.get("sender_account", ""), placeholder="ACC001")
        receiver = c2.text_input("Receiver account", values.get("receiver_account") or "",
                                 placeholder="ACC002 (transfers only)")
        beneficiary = c3.text_input("Beneficiary", values.get("beneficiary_id") or "",
                                    placeholder="BEN002 (transfer / payment)")
        device = c4.text_input("Device", values.get("device_id", ""), placeholder="DEV001")
        c1, c2, c3, c4 = st.columns(4)
        amount = c1.number_input("Amount", min_value=0.0, value=float(values.get("amount", 0.0)), step=100.0,
                                 format="%.2f")
        currency = c2.selectbox("Currency", CURRENCIES, index=CURRENCIES.index(values.get("currency", "MAD")))
        when = values.get("timestamp") or datetime.now().replace(second=0, microsecond=0)
        day = c3.date_input("Date", when.date(), format="DD/MM/YYYY")
        hour = c4.time_input("Time", when.time(), step=60)
        location = st.text_input("City", values.get("location") or "", placeholder="Casablanca")
        st.caption("For a transfer, leave Beneficiary empty to use the receiver (ACC012 → BEN012).")
        label = "Create the transaction" if new else "Save changes"
        if not st.form_submit_button(label, type="primary"):
            return None
    receiver = receiver.strip().upper() or None
    beneficiary = beneficiary.strip().upper() or None
    if kind == "transfer" and receiver and not beneficiary:
        beneficiary = "BEN" + receiver[3:]
    doc = {"transaction_id": tx_id.strip().upper(), "sender_account": sender.strip().upper(),
           "receiver_account": receiver if kind == "transfer" else None,
           "beneficiary_id": beneficiary if kind in ("transfer", "payment") else None,
           "device_id": device.strip().upper(), "amount": round(amount, 2), "currency": currency,
           "timestamp": datetime.combine(day, hour), "transaction_type": kind, "status": status,
           "channel": channel, "location": location.strip() or None}
    return {k: v for k, v in doc.items() if v is not None}


def report(result, verb: str) -> None:
    level = "ok" if result.graph_synced else "warn"
    st.session_state["tx_notice"] = (level, f"{result.transaction_id} {verb}. " + (
        "MongoDB and Neo4j are up to date." if result.graph_synced else result.message))
    log.info("%s %s transaction %s", me["username"], verb, result.transaction_id)
    st.rerun()


browse, create, upload = st.tabs([":material/table: All transactions", ":material/add: New transaction",
                                  ":material/upload: Import a file"])

# -- List + edit / delete -----------------------------------------------------------------------------------------
with browse:
    with st.container(key="card_txfilters"):
        c1, c2, c3 = st.columns([1.4, 1, 1])
        search = c1.text_input("Search an account, device or transaction id", placeholder="ACC021, DEV119, TRX0369…")
        types = c2.multiselect("Type", TRANSACTION_TYPES, placeholder="All types")
        statuses = c3.multiselect("Status", STATUSES, placeholder="All statuses")
    query: dict = {}
    if types:
        query["transaction_type"] = {"$in": types}
    if statuses:
        query["status"] = {"$in": statuses}
    if search.strip():
        term = search.strip().upper()
        query["$or"] = [{field: term} for field in ("transaction_id", "sender_account", "receiver_account",
                                                     "beneficiary_id", "device_id")]
    docs = list(db[TRANSACTIONS].find(query, {"_id": 0}).sort("timestamp", -1).limit(1000))

    st.write("")
    with st.container(key="card_txlist"):
        st.markdown(f'<p class="card-title">{len(docs)} transactions</p>'
                    '<p class="card-sub">Select a row to edit or delete it</p>', unsafe_allow_html=True)
        selected = None
        if not docs:
            st.info("No transaction matches.")
        else:
            columns = ["transaction_id", "timestamp", "transaction_type", "sender_account", "receiver_account",
                       "beneficiary_id", "device_id", "amount", "currency", "status", "channel", "location"]
            frame = pd.DataFrame(docs).reindex(columns=columns)
            text_cols = ["receiver_account", "beneficiary_id", "location"]
            frame[text_cols] = frame[text_cols].fillna("")
            event = st.dataframe(frame, hide_index=True, use_container_width=True, on_select="rerun",
                                 selection_mode="single-row", key="tx_table", height=420,
                                 column_config={"amount": st.column_config.NumberColumn(format="%.2f"),
                                                "timestamp": st.column_config.DatetimeColumn(format="DD MMM YYYY HH:mm")})
            rows = event.selection.rows if event and event.selection else []
            if rows:
                selected = docs[rows[0]]

    if selected is not None:
        st.write("")
        with st.container(key="card_txedit"):
            tid = selected["transaction_id"]
            st.markdown(f'<p class="card-title">Edit {tid}</p>'
                        '<p class="card-sub">The id cannot change. Saving updates MongoDB, then the graph.</p>',
                        unsafe_allow_html=True)
            doc = transaction_form(f"edit_{tid}", selected, new=False)
            if doc is not None:
                doc.pop("transaction_id", None)
                for field in ("receiver_account", "beneficiary_id", "location"):
                    doc.setdefault(field, None)
                try:
                    report(service.update(tid, doc, me["role"]), "updated")
                except ValidationError as exc:
                    st.error("The transaction was not saved:\n\n- " + "\n- ".join(exc.errors))
            st.divider()
            d1, d2 = st.columns([3, 1], vertical_alignment="center")
            sure = d1.checkbox(f"I want to delete {tid} (it is removed from MongoDB and from the graph)",
                               key=f"sure_{tid}")
            if d2.button("Delete", key=f"del_{tid}", icon=":material/delete:", disabled=not sure,
                         use_container_width=True):
                report(service.delete(tid, me["role"]), "deleted")

# -- Create --------------------------------------------------------------------------------------------------------
with create:
    with st.container(key="card_txnew"):
        st.markdown('<p class="card-title">New transaction</p>'
                    '<p class="card-sub">Checked against the schema, saved in MongoDB, then drawn in Neo4j.</p>',
                    unsafe_allow_html=True)
        doc = transaction_form("new_tx", {"transaction_id": next_id()}, new=True)
        if doc is not None:
            if doc.get("amount", 0) <= 0:
                st.error("The amount must be greater than 0.")
            else:
                try:
                    report(service.create(doc, me["role"]), "created")
                except ValidationError as exc:
                    st.error("The transaction was not created:\n\n- " + "\n- ".join(exc.errors))

# -- Import --------------------------------------------------------------------------------------------------------
with upload:
    with st.container(key="card_txupload"):
        st.markdown('<p class="card-title">Import a file</p>'
                    '<p class="card-sub">JSON (array of transactions) or CSV with the same field names. '
                    'Valid rows are imported, invalid rows are listed with the reason, transactions '
                    'already present are skipped.</p>', unsafe_allow_html=True)
        file = st.file_uploader("File", type=["json", "csv"], label_visibility="collapsed")
        if file is not None:
            try:
                rows = parse_content(file.name, file.getvalue())
            except (ValueError, UnicodeDecodeError) as exc:
                st.error(f"The file cannot be read: {exc}")
                rows = None
            if rows is not None:
                st.markdown(f"**{len(rows)} rows** in `{theme.esc(file.name)}`. First rows:")
                st.dataframe(pd.DataFrame(rows[:5]).fillna(""), hide_index=True, use_container_width=True)
                if st.button("Import", type="primary", icon=":material/upload:"):
                    result = import_transactions(db, rows, me["role"])
                    graph_note = ""
                    if result.inserted_ids:
                        new_docs = list(db[TRANSACTIONS].find({"transaction_id": {"$in": result.inserted_ids}},
                                                              {"_id": 0}))
                        try:
                            project_transactions(data.driver(), new_docs, data.neo4j_database())
                            graph_note = " Neo4j is up to date."
                        except Exception as exc:  # noqa: BLE001 - reported to the admin
                            log.error("Graph projection after import failed: %s", exc)
                            graph_note = " Neo4j could not be updated: run scripts/sync_graph.py."
                    log.info("%s imported %s: %s", me["username"], file.name, result.summary())
                    st.session_state["import_result"] = (file.name, result, graph_note)
        last = st.session_state.get("import_result")
        if last:
            name, result, graph_note = last
            k = st.columns(4)
            k[0].markdown(theme.kpi("Rows read", str(result.total), theme.esc(name), theme.BLUE), unsafe_allow_html=True)
            k[1].markdown(theme.kpi("Imported", str(result.inserted), "new transactions", theme.GREEN),
                          unsafe_allow_html=True)
            k[2].markdown(theme.kpi("Duplicates", str(len(result.duplicates)), "already in the database", theme.YELLOW),
                          unsafe_allow_html=True)
            k[3].markdown(theme.kpi("Rejected", str(len(result.rejected)), "see the reasons below", theme.ORANGE,
                                    theme.ORANGE if result.rejected else theme.INK), unsafe_allow_html=True)
            st.write("")
            st.caption(result.summary() + "." + graph_note + " Run an analysis to check the new data.")
            if result.rejected:
                st.dataframe(pd.DataFrame([{"Row": r.line, "Transaction": r.transaction_id or "–",
                                            "Reason": "; ".join(r.errors)} for r in result.rejected]),
                             hide_index=True, use_container_width=True,
                             column_config={"Reason": st.column_config.TextColumn(width="large")})
