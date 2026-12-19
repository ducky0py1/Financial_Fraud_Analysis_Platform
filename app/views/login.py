"""Login form (SCRUM-44). Passwords are checked against the bcrypt hashes stored in MongoDB."""

from __future__ import annotations

import base64
import logging
from pathlib import Path

import streamlit as st

from app import data, theme
from mongo.users import authenticate

log = logging.getLogger(__name__)

_BG = Path(__file__).resolve().parent.parent / "assets" / "login_bg.svg"


def _background_css() -> str:
    """Dark network of small dots with yellow suspicious chains, behind the login card."""
    try:
        data = base64.b64encode(_BG.read_bytes()).decode()
    except OSError:  # the page still works without the picture
        return ".stApp { background: #0a1328; }"
    return (f'.stApp {{ background: #0a1328 url("data:image/svg+xml;base64,{data}") center / cover no-repeat fixed; }}'
            '.login-tagline { color: #ffffff; font: 600 30px/38px "Lora", serif; text-align: center; margin: 7vh 0 6px; }'
            '.login-kicker { color: #ffcc33; font-size: 12px; font-weight: 700; letter-spacing: .3em; text-align: center; margin-bottom: 22px; }'
            'div[class*="st-key-card_login"] { box-shadow: 0 10px 40px rgba(0,0,0,.45); }'
            'div[class*="st-key-card_login"] [data-testid="stCaptionContainer"] { color: #4a5878; }')


def render() -> None:
    st.markdown('<style>[data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"] {display:none}'
                + _background_css() + '</style>', unsafe_allow_html=True)
    _, middle, _ = st.columns([1, 1.1, 1])
    with middle:
        st.markdown('<div class="login-tagline">Seeing fraud in the links</div>'
                    '<div class="login-kicker">MONGODB · NEO4J · EXPLAINABLE RULES</div>', unsafe_allow_html=True)
        with st.container(key="card_login"):
            st.markdown(f'<div class="login-brand">{theme.LOGO_SVG}<span>{theme.APP_NAME}</span></div>'
                        '<p class="card-sub" style="margin-top:6px">Financial fraud analysis platform</p>',
                        unsafe_allow_html=True)
            with st.form("login", border=False):
                username = st.text_input("Username", autocomplete="username")
                password = st.text_input("Password", type="password", autocomplete="current-password")
                submitted = st.form_submit_button("Sign in", type="primary", use_container_width=True)
            if submitted:
                user = authenticate(data.database(), username.strip(), password)
                if user is None:
                    log.warning("Failed login for %r", username)
                    st.error("Wrong username or password, or the account is disabled.")
                else:
                    log.info("User %s signed in", user["username"])
                    st.session_state["user"] = {"username": user["username"], "role": user["role"],
                                                "full_name": user.get("full_name")}
                    st.rerun()
            st.caption("No account yet? An administrator creates it with `python scripts/create_user.py`.")


def logout() -> None:
    user = st.session_state.pop("user", None)
    if user:
        log.info("User %s signed out", user["username"])
    st.session_state.clear()
    st.rerun()


def require(page: str) -> dict:
    """Stop the page if the signed-in user's role may not open it."""
    from app.permissions import can_access

    user = data.current_user()
    if user is None or not can_access(user["role"], page):
        st.error("You do not have access to this page.")
        st.stop()
    return user
