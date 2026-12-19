"""Entry point: streamlit run app/streamlit_app.py"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import streamlit as st  # noqa: E402

from app import data, theme  # noqa: E402
from app.permissions import can_access  # noqa: E402
from app.views import login  # noqa: E402
from logging_setup import setup_logging  # noqa: E402

VIEWS = ROOT / "app" / "views"

st.set_page_config(page_title=theme.APP_NAME, page_icon=":material/hub:", layout="wide")
setup_logging()
theme.apply()

user = data.current_user()
if user is None:
    login.render()
    st.stop()

role = user["role"]
monitoring = [
    st.Page(VIEWS / "overview.py", title="Overview", icon=":material/dashboard:", default=True),
    st.Page(VIEWS / "alerts.py", title="Alerts", icon=":material/notifications:"),
    st.Page(VIEWS / "network_explorer.py", title="Network explorer", icon=":material/hub:"),
    st.Page(VIEWS / "analyses.py", title="Analyses", icon=":material/history:"),
]
sections = {"Monitoring": monitoring}
if can_access(role, "users"):
    sections["Administration"] = [
        st.Page(VIEWS / "transactions.py", title="Transactions", icon=":material/receipt_long:"),
        st.Page(VIEWS / "users.py", title="Users", icon=":material/group:"),
    ]

st.logo(str(ROOT / "app" / "assets" / "logo.svg"), size="large",
        icon_image=str(ROOT / "app" / "assets" / "icon.svg"))
page = st.navigation(sections)

with st.sidebar:
    name = user.get("full_name") or user["username"]
    parts = name.split()
    initials = theme.esc((parts[0][0] + parts[-1][0]) if len(parts) > 1 else name[:2]).upper()
    st.markdown(f'<div class="side-user"><span class="avatar">{initials}</span><div><b>{theme.esc(name)}</b>'
                f'<small>{"Administrator" if role == "admin" else "Financial analyst"}</small></div></div>',
                unsafe_allow_html=True)
    if st.button("Log out", icon=":material/logout:", use_container_width=True):
        login.logout()

page.run()
