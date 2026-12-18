"""Transactions (admin only). Read-only list for now: import and create/edit/delete come in sprint 5."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from app import data, theme
from app.views.common import sync_pill
from app.views.login import require
from mongo.schema import STATUSES, TRANSACTION_TYPES, TRANSACTIONS

require("transactions")
db = data.database()
left, right = st.columns([3, 1.4], vertical_alignment="bottom")
with left:
    theme.header("Administration › Transactions", "Transactions")
with right:
    st.markdown(f'<div style="text-align:right">{sync_pill()}</div>', unsafe_allow_html=True)
st.write("")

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
                '<p class="card-sub">Import and create / edit / delete arrive in the next sprint.</p>',
                unsafe_allow_html=True)
    frame = pd.DataFrame(docs)
    if frame.empty:
        st.info("No transaction matches.")
    else:
        st.dataframe(frame, hide_index=True, use_container_width=True,
                     column_config={"amount": st.column_config.NumberColumn("amount (MAD)", format="%.2f"),
                                    "timestamp": st.column_config.DatetimeColumn(format="DD MMM YYYY HH:mm")})
