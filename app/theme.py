"""Visual theme of the platform (design direction D, based on the project design system).

Colours: blue = trust/structure, yellow = attention, orange = high risk,
teal = devices, violet = merchants. Inter for the interface, Lora for figures.
"""

from __future__ import annotations

import html

import streamlit as st

APP_NAME = "Excellia"

BLUE = "#0031e1"
NAVY = "#0d2c7a"
INK = "#0b1b3a"
MUTED = "#4a5878"
LINE = "#d5dceb"
YELLOW = "#f5b800"
YELLOW_INK = "#8a6100"
ORANGE = "#c2410c"
TEAL = "#2dd4bf"
VIOLET = "#6d4fd8"
GREEN = "#15803d"
DARK = "#0a1328"

PRIORITY_STYLE = {
    "high": ("High", "#c2410c", "#ffe4d5"),
    "medium": ("Medium", "#8a6100", "#fff3c4"),
    "low": ("Low", "#0d2c7a", "#dfe8fb"),
}
RULE_NAMES = {"R1": "Shared device", "R2": "Common beneficiary", "R3": "Transfer chain"}
RULE_COLORS = {"R1": BLUE, "R2": TEAL, "R3": YELLOW}

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Lora:wght@500;600&display=swap');
html, body, [class*="css"], .stMarkdown, button, input, textarea, select { font-family: 'Inter', system-ui, sans-serif; }
.block-container { padding-top: 1.6rem; padding-bottom: 2rem; max-width: 1480px; }
h1, h2, h3 { font-family: 'Inter', system-ui, sans-serif !important; color: #0b1b3a; letter-spacing: 0; }
[data-testid="stHeader"] { background: transparent; }

/* Sidebar: navy */
[data-testid="stSidebar"] { background: #0d2c7a; }
[data-testid="stSidebarHeader"] img, [data-testid="stLogo"] { height: 32px; max-width: 180px; }
[data-testid="stSidebar"] * { color: #dfe8fb; }
[data-testid="stSidebarNavSeparator"] { border-color: rgba(255,255,255,.15); }
[data-testid="stSidebarNavLink"] { border-radius: 8px; }
[data-testid="stSidebarNavLink"][aria-current="page"] { background: rgba(255,255,255,.12); box-shadow: inset 3px 0 0 #f5b800; }
[data-testid="stSidebarNavLink"] span { color: #dfe8fb !important; font-size: 14px; }
[data-testid="stSidebarNavLink"][aria-current="page"] span { color: #ffffff !important; font-weight: 600; }
[data-testid="stNavSectionHeader"] { color: #9fb0d0 !important; font-size: 11px !important; letter-spacing: .08em; text-transform: uppercase; }
[data-testid="stSidebar"] .stButton button { background: transparent; border: 1px solid rgba(255,255,255,.3); color: #ffffff; }
[data-testid="stSidebar"] .stButton button:hover { border-color: #f5b800; color: #f5b800; }

/* Cards: keyed containers */
div[class*="st-key-card"] { background: #ffffff; border-radius: 12px; padding: 18px 20px;
  box-shadow: 0 1px 2px rgba(11,27,58,.08), 0 4px 12px rgba(11,27,58,.06); }
div[class*="st-key-dark"] { background: #0a1328; border-radius: 12px; padding: 18px 20px; color: #eaf0fb; }
div[class*="st-key-dark"] h2, div[class*="st-key-dark"] p, div[class*="st-key-dark"] span { color: #eaf0fb; }

.kpi { background: #ffffff; border-radius: 10px; padding: 14px 18px; border-top: 3px solid var(--c);
  box-shadow: 0 1px 2px rgba(11,27,58,.08), 0 4px 12px rgba(11,27,58,.06); height: 100%; }
.kpi .lbl { font-size: 12px; font-weight: 600; color: #4a5878; }
.kpi .val { font: 600 30px/36px 'Lora', serif; color: #0b1b3a; margin-top: 6px; }
.kpi .val small { font-size: 15px; color: #4a5878; }
.kpi .sub { font-size: 12px; color: #4a5878; }
.card-title { font-size: 18px !important; line-height: 26px; font-weight: 600; margin: 0; }
.card-sub { font-size: 13px !important; line-height: 19px; color: #4a5878; margin: 0 0 10px !important; }
.dark .card-sub { color: #9fb0d0; }
.badge { display: inline-block; font-size: 12px; font-weight: 600; padding: 2px 9px; border-radius: 4px; }
.mono { font-family: 'Lora', serif; }
.legend { display: flex; gap: 14px; flex-wrap: wrap; font-size: 12px; color: #9fb0d0; }
.legend span { display: inline-flex; align-items: center; gap: 5px; }
.dot { width: 8px; height: 8px; border-radius: 50%; display: inline-block; }
.callout { background: #111d3a; border: 1px solid #24345a; border-radius: 8px; padding: 10px 12px; font-size: 12px; line-height: 17px; color: #eaf0fb; height: 100%; }
.callout b { color: #ffcc33; }
.queue-row { display: grid; grid-template-columns: 80px 46px minmax(0,1fr) 80px; gap: 10px; align-items: center;
  font-size: 13px; padding: 9px 0; border-bottom: 1px solid #eaeff8; }
.queue-head { font-size: 12px; font-weight: 600; color: #4a5878; border-bottom: 1px solid #d5dceb; }
.prio-bar { display: flex; height: 14px; border-radius: 7px; overflow: hidden; margin: 10px 0; }
.status-row { display: flex; justify-content: space-between; font-size: 13px; padding: 8px 0; border-bottom: 1px solid #d5dceb; }
.chain { display: flex; align-items: flex-start; overflow-x: auto; padding: 8px 0 4px; }
.chain .node { width: 92px; flex-shrink: 0; display: flex; flex-direction: column; align-items: center; text-align: center; }
.chain .role { font-size: 11px; font-weight: 600; letter-spacing: .06em; text-transform: uppercase; color: #9fb0d0; }
.chain .circle { width: 22px; height: 22px; border-radius: 50%; border: 4px solid #0a1328; margin-top: 10px; }
.chain .id { font: 600 14px 'Lora', serif; color: #eaf0fb; margin-top: 10px; }
.chain .meta { font-size: 12px; color: #9fb0d0; }
.chain .dev { font-size: 11px; color: #9fb0d0; margin-top: 4px; }
.chain .link { flex: 1; min-width: 92px; display: flex; flex-direction: column; align-items: center; padding-top: 25px; }
.chain .amt { font: 600 12px 'Lora', serif; color: #ffd65c; white-space: nowrap; }
.chain .line { width: 100%; display: flex; align-items: center; margin-top: 6px; }
.chain .line i { flex: 1; height: 2px; background: #ffcc33; }
.chain .line b { width: 11px; height: 11px; border-radius: 50%; background: #ffcc33; }
.chain .line em { width: 0; height: 0; border-top: 6px solid transparent; border-bottom: 6px solid transparent; border-left: 9px solid #ffcc33; }
.chain .tx { font-size: 11px; color: #9fb0d0; margin-top: 6px; white-space: nowrap; }
.login-brand { display: flex; align-items: center; gap: 10px; font-weight: 700; font-size: 22px; color: #0d2c7a; }
</style>
"""

LOGO_SVG = ('<svg width="30" height="30" viewBox="0 0 30 30" aria-hidden="true"><circle cx="8" cy="15" r="3.5" fill="#f5b800"/>'
            '<circle cx="22" cy="8" r="3.5" fill="#6b9bff"/><circle cx="22" cy="22" r="3.5" fill="#2dd4bf"/>'
            '<path d="M8 15L22 8M8 15L22 22M22 8L22 22" stroke="currentColor" stroke-width="1.5"/></svg>')


def apply() -> None:
    st.markdown(CSS + SIDEBAR_EXTRA, unsafe_allow_html=True)


def esc(value) -> str:
    return html.escape(str(value))


def badge(priority: str) -> str:
    label, color, background = PRIORITY_STYLE.get(priority, (priority, INK, "#eaeff8"))
    return f'<span class="badge" style="color:{color};background:{background}">{label}</span>'


def kpi(label: str, value: str, sub: str, color: str, value_color: str = INK) -> str:
    return (f'<div class="kpi" style="--c:{color}"><div class="lbl">{esc(label)}</div>'
            f'<div class="val" style="color:{value_color}">{value}</div><div class="sub">{sub}</div></div>')


def money(amount: float) -> str:
    return f"{amount:,.2f} MAD"


def short_money(amount: float) -> str:
    if amount >= 1_000_000:
        return f"{amount / 1_000_000:.2f} M"
    if amount >= 1_000:
        return f"{amount / 1_000:.1f} k"
    return f"{amount:,.0f}"


SIDEBAR_EXTRA = """
<style>
.side-brand { display: flex; align-items: center; gap: 10px; font-weight: 700; font-size: 19px; color: #ffffff; padding: 4px 4px 10px; }
.side-brand svg { color: #ffffff; }
.side-user { display: flex; align-items: center; gap: 10px; padding: 14px 4px 8px; border-top: 1px solid rgba(255,255,255,.15); margin-top: 10px; }
.side-user .avatar { width: 34px; height: 34px; border-radius: 50%; background: #f5b800; color: #0d2c7a !important; font-weight: 700;
  display: inline-flex; align-items: center; justify-content: center; font-size: 13px; }
.side-user b { display: block; font-size: 14px; color: #ffffff; }
.side-user small { font-size: 12px; color: #9fb0d0 !important; }
.crumb { font-size: 12px; color: #4a5878; }
.page-title { font-size: 28px; line-height: 34px; font-weight: 700; color: #0b1b3a; margin: 2px 0 0; }
.pill { display: inline-flex; align-items: center; gap: 6px; font-size: 13px; padding: 6px 12px; border-radius: 999px;
  background: #ffffff; border: 1px solid #d5dceb; color: #0b1b3a; white-space: nowrap; }
.pill.ok { color: #15803d; border-color: #bfe3cb; background: #effaf2; }
.pill.warn { color: #8a6100; border-color: #f3dc9a; background: #fff8e1; }
.why { font-size: 14px; line-height: 21px; color: #0b1b3a; }
.ent { display: flex; flex-wrap: wrap; gap: 6px; margin: 4px 0 10px; }
.ent span { font: 500 12px 'Lora', serif; padding: 3px 8px; border-radius: 4px; background: #eaeff8; color: #0d2c7a; }
.hop { display: grid; grid-template-columns: 70px minmax(0,1fr) 92px; gap: 10px; align-items: center; font-size: 13px; padding: 5px 0; }
.hop .bar { height: 10px; border-radius: 5px; background: #eaeff8; overflow: hidden; }
.hop .bar i { display: block; height: 100%; background: #6d4fd8; border-radius: 5px; }
.hop .v { font-family: 'Lora', serif; text-align: right; }
.ring { display: flex; gap: 22px; align-items: center; flex-wrap: wrap; padding: 6px 0; }
.ring .hub { text-align: center; }
.ring .spokes { display: flex; flex-direction: column; gap: 8px; }
.ring .spoke { display: flex; align-items: center; gap: 10px; font-size: 13px; color: #eaf0fb; }
.ring .spoke i { width: 60px; height: 2px; background: #ffcc33; display: inline-block; }
</style>
"""


def header(crumb: str, title: str) -> None:
    st.markdown(f'<div class="crumb">{esc(crumb)}</div><div class="page-title">{esc(title)}</div>',
                unsafe_allow_html=True)
