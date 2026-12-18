"""Dark network of small dots drawn with pyvis (vis.js), in the colours of the approved design."""

from __future__ import annotations

from pyvis.network import Network

DARK = "#0a1328"
COLORS = {
    "account": "#6b9bff",
    "device": "#2dd4bf",
    "merchant": "#a78bfa",
    "atm": "#9fb0d0",
    "flagged": "#ff8a5c",
}
EDGE = "rgba(159,176,208,0.28)"
SUSPICIOUS = "#ffcc33"
LABELS = {"account": "Account", "device": "Device", "merchant": "Merchant", "atm": "ATM / branch"}


def build_html(data: dict, flagged: dict[str, str] | None = None, suspicious_tx: set[str] | None = None,
               height: int = 460, labels: bool = False) -> str:
    """Return a standalone HTML page with the network.

    flagged maps an entity id to its alert priority, suspicious_tx is the set of
    transactions inside an alert: their links are drawn in yellow.
    """
    flagged = flagged or {}
    suspicious_tx = suspicious_tx or set()
    ids = {n["id"] for n in data["nodes"]}
    # A person beneficiary is drawn as the receiving account (BEN071 -> ACC071).
    flagged = {(("ACC" + k[3:]) if k.startswith("BEN") and ("ACC" + k[3:]) in ids else k): v
               for k, v in flagged.items()}

    net = Network(height=f"{height}px", width="100%", bgcolor=DARK, font_color="#eaf0fb",
                  cdn_resources="in_line", directed=True)
    for n in data["nodes"]:
        is_flagged = n["id"] in flagged
        color = COLORS["flagged"] if is_flagged and n["kind"] == "account" else COLORS[n["kind"]]
        size = 4 + min(n["transactions"], 30) * 0.18
        if is_flagged:
            size += 3
        title = f"{LABELS[n['kind']]} {n['id']}\n{n['transactions']} operations"
        if is_flagged:
            title += f"\nIn an alert ({flagged[n['id']]} priority)"
        net.add_node(n["id"], label=n["id"] if labels or is_flagged else " ", title=title,
                     color={"background": color, "border": color,
                            "highlight": {"background": "#ffffff", "border": SUSPICIOUS}},
                     borderWidth=0, size=size, shape="dot",
                     font={"size": 11, "color": "#eaf0fb", "face": "Inter"})
    for e in data["edges"]:
        hot = bool(suspicious_tx.intersection(e["transactions"]))
        title = f"{e['kind']} · {len(e['transactions'])} op. · {e['amount']:,.0f} MAD"
        net.add_edge(e["source"], e["target"], title=title, color=SUSPICIOUS if hot else EDGE,
                     width=2.2 if hot else 0.6, arrows={"to": {"enabled": e["kind"] == "transfer", "scaleFactor": 0.4}},
                     smooth=False)
    net.set_options("""
    {"physics": {"solver": "forceAtlas2Based",
                 "forceAtlas2Based": {"gravitationalConstant": -38, "springLength": 60, "avoidOverlap": 0.4},
                 "stabilization": {"iterations": 250}},
     "interaction": {"hover": true, "tooltipDelay": 80, "navigationButtons": false},
     "edges": {"selectionWidth": 2}}
    """)
    html = net.generate_html(notebook=False)
    # Keep the dark panel edge to edge inside the Streamlit iframe.
    return html.replace("<body>", f'<body style="margin:0;background:{DARK}">').replace(
        "border: 1px solid lightgray;", "border: none;")


def legend_html() -> str:
    items = [("Account", COLORS["account"]), ("Device", COLORS["device"]), ("Merchant", COLORS["merchant"]),
             ("ATM / branch", COLORS["atm"]), ("Account in an alert", COLORS["flagged"])]
    parts = [f'<span><i class="dot" style="background:{c}"></i>{label}</span>' for label, c in items]
    parts.append(f'<span><i style="display:inline-block;width:16px;height:2px;background:{SUSPICIOUS}"></i>'
                 'Suspicious link</span>')
    return '<div class="legend">' + "".join(parts) + "</div>"
