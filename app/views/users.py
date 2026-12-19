"""User administration (admin only): create accounts, change role, disable, reset password."""

from __future__ import annotations

import logging

import pandas as pd
import streamlit as st

from app import data, theme
from app.views.login import require
from mongo.collections import ROLES
from mongo.users import UserError, create_user, list_users, reset_password, set_active, set_full_name, set_role

log = logging.getLogger(__name__)
me = require("users")
db = data.database()
theme.header("Administration › Users", "Users")
st.write("")

message = st.session_state.pop("users_message", None)
if message:
    st.success(message)

users = list_users(db)
left, right = st.columns([1.6, 1])
with left:
    with st.container(key="card_users"):
        st.markdown(f'<p class="card-title">{len(users)} accounts</p>'
                    '<p class="card-sub">Passwords are stored as bcrypt hashes, never in clear.</p>',
                    unsafe_allow_html=True)
        frame = pd.DataFrame([{"Username": u["username"], "Full name": u.get("full_name") or "", "Role": u["role"], "Active": u["active"],
                               "Created": u.get("created_at"), "Last login": u.get("last_login")} for u in users])
        st.dataframe(frame, hide_index=True, use_container_width=True,
                     column_config={"Created": st.column_config.DatetimeColumn(format="DD MMM YYYY"),
                                    "Last login": st.column_config.DatetimeColumn(format="DD MMM YYYY HH:mm")})

with right:
    with st.container(key="card_newuser"):
        st.markdown('<p class="card-title">New account</p>', unsafe_allow_html=True)
        with st.form("new_user", clear_on_submit=True, border=False):
            username = st.text_input("Username")
            full_name = st.text_input("Full name", placeholder="Shown in the app and in PDF reports")
            password = st.text_input("Temporary password", type="password", help="At least 8 characters")
            role = st.selectbox("Role", ROLES, index=1, format_func=lambda r: "Administrator" if r == "admin" else "Analyst")
            if st.form_submit_button("Create", type="primary", use_container_width=True):
                try:
                    create_user(db, username.strip(), password, role, full_name)
                except UserError as exc:
                    st.error(str(exc))
                else:
                    log.info("%s created user %s (%s)", me["username"], username, role)
                    st.session_state["users_message"] = f"Account {username.strip()} created."
                    st.rerun()

st.write("")
with st.container(key="card_edituser"):
    st.markdown('<p class="card-title">Edit an account</p>', unsafe_allow_html=True)
    names = [u["username"] for u in users]
    if names:
        c1, c5, c2, c3, c4 = st.columns([1.1, 1.4, 1, 0.8, 1.3], vertical_alignment="bottom")
        target = c1.selectbox("Account", names)
        current = next(u for u in users if u["username"] == target)
        new_name = c5.text_input("Full name", value=current.get("full_name") or "", key=f"name_{target}")
        new_role = c2.selectbox("Role", ROLES, index=ROLES.index(current["role"]), key="edit_role")
        active = c3.toggle("Active", value=current["active"], key=f"active_{target}")
        new_password = c4.text_input("New password (optional)", type="password", key="edit_pw")
        if st.button("Save changes", type="primary"):
            try:
                if new_name.strip() != (current.get("full_name") or ""):
                    set_full_name(db, target, new_name)
                    if target == me["username"]:
                        st.session_state["user"]["full_name"] = new_name.strip() or None
                if new_role != current["role"]:
                    set_role(db, target, new_role)
                if active != current["active"]:
                    set_active(db, target, active)
                if new_password:
                    reset_password(db, target, new_password)
            except UserError as exc:
                st.error(str(exc))
            else:
                log.info("%s updated user %s", me["username"], target)
                st.session_state["users_message"] = f"Account {target} updated."
                st.rerun()
