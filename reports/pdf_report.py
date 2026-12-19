"""PDF report of an analysis (SCRUM-51, SCRUM-52).

Sections: cover with the context (run, date, author, filters), summary (key figures,
alerts by rule and by priority), one sheet per alert (why, path, entities,
transactions) and an appendix with the rules. Built with reportlab only.
"""

from __future__ import annotations

import io
from dataclasses import dataclass, field
from datetime import datetime

from reportlab.graphics.shapes import Circle, Drawing, Line, Polygon, Rect, String, Wedge
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (CondPageBreak, Flowable, PageBreak, Paragraph, SimpleDocTemplate,
                                Spacer, Table, TableStyle)

APP_NAME = "Excellia"
NAVY = colors.HexColor("#0d2c7a")
BLUE = colors.HexColor("#0031e1")
INK = colors.HexColor("#0b1b3a")
MUTED = colors.HexColor("#4a5878")
LINE = colors.HexColor("#d5dceb")
SOFT = colors.HexColor("#eaeff8")
YELLOW = colors.HexColor("#f5b800")
CHAIN = colors.HexColor("#ffcc33")
TEAL = colors.HexColor("#2dd4bf")
VIOLET = colors.HexColor("#6d4fd8")
ORANGE = colors.HexColor("#c2410c")
FLAG = colors.HexColor("#ff8a5c")
ACCOUNT = colors.HexColor("#6b9bff")
DARK = colors.HexColor("#0a1328")
DARK_MUTED = colors.HexColor("#9fb0d0")

RULE_NAMES = {"R1": "Shared device", "R2": "Common beneficiary", "R3": "Transfer chain"}
RULE_COLORS = {"R1": BLUE, "R2": TEAL, "R3": YELLOW}
PRIORITY = {"high": ("High", ORANGE, colors.HexColor("#ffe4d5")),
            "medium": ("Medium", colors.HexColor("#8a6100"), colors.HexColor("#fff3c4")),
            "low": ("Low", NAVY, colors.HexColor("#dfe8fb"))}
RULE_TEXT = {
    "R1": "A personal device (web or mobile) used by at least {r1} different accounts within {r1d} days. "
          "ATMs and branch terminals are not counted: they are shared by nature.",
    "R2": "At least {r2} different accounts sending a transfer to the same beneficiary within {r2h} hours. "
          "Failed transfers and payments to merchants are not counted.",
    "R3": "At least {r3} successive transfers A → B → C → D, each later than the previous one, all within "
          "{r3h} hours of the first, without going back to an account already in the chain.",
}

PAGE_W, PAGE_H = A4
MARGIN = 18 * mm
WIDTH = PAGE_W - 2 * MARGIN


def _style(name, size=9.5, leading=None, color=INK, font="Helvetica", **kw):
    return ParagraphStyle(name, fontName=font, fontSize=size, leading=leading or size * 1.4, textColor=color,
                          alignment=TA_LEFT, **kw)


S = {
    "h1": _style("h1", 22, 27, font="Helvetica-Bold"),
    "h2": _style("h2", 14, 18, font="Helvetica-Bold", spaceBefore=4, spaceAfter=6),
    "h3": _style("h3", 10.5, 14, font="Helvetica-Bold", spaceAfter=3),
    "body": _style("body"),
    "muted": _style("muted", 8.5, color=MUTED),
    "small": _style("small", 7.5, 9.5, color=MUTED),
    "cell": _style("cell", 7.5, 9.5),
    "cellb": _style("cellb", 7.5, 9.5, font="Helvetica-Bold", color=MUTED),
}


@dataclass
class ReportContext:
    """What the report covers: the run, who asked for it and the filters of the Alerts page."""
    generated_by: str
    run: dict | None
    alerts: list[dict]
    transactions: dict[str, dict]
    overview: dict
    filters: dict = field(default_factory=dict)
    thresholds: dict = field(default_factory=dict)
    generated_at: datetime = field(default_factory=datetime.now)


# -- Small drawings --------------------------------------------------------------------------------------------
class KpiRow(Flowable):
    def __init__(self, items: list[tuple[str, str, str, colors.Color]]):
        super().__init__()
        self.items = items
        self.height = 21 * mm

    def wrap(self, *_):
        return WIDTH, self.height

    def draw(self):
        c = self.canv
        gap = 3 * mm
        w = (WIDTH - gap * (len(self.items) - 1)) / len(self.items)
        for i, (label, value, sub, color) in enumerate(self.items):
            x = i * (w + gap)
            c.setFillColor(colors.white)
            c.setStrokeColor(LINE)
            c.roundRect(x, 0, w, self.height, 2 * mm, stroke=1, fill=1)
            c.setFillColor(color)
            c.rect(x + 0.6, self.height - 1.2 * mm, w - 1.2, 1.2 * mm, stroke=0, fill=1)
            c.setFillColor(MUTED)
            c.setFont("Helvetica-Bold", 7)
            c.drawString(x + 3 * mm, self.height - 5.5 * mm, label)
            c.setFillColor(ORANGE if label == "High priority" else INK)
            c.setFont("Times-Bold", 17)
            c.drawString(x + 3 * mm, self.height - 12.5 * mm, value)
            c.setFillColor(MUTED)
            c.setFont("Helvetica", 6.5)
            c.drawString(x + 3 * mm, 3 * mm, sub)


def donut(by_rule: dict[str, int]) -> Drawing:
    d = Drawing(WIDTH / 2, 42 * mm)
    total = sum(by_rule.values()) or 1
    cx, cy, r = 22 * mm, 21 * mm, 18 * mm
    start = 90
    for rule, n in by_rule.items():
        sweep = 360 * n / total
        if n:
            d.add(Wedge(cx, cy, r, start - sweep, start, fillColor=RULE_COLORS[rule], strokeColor=colors.white,
                        strokeWidth=1.5, radius1=r * 0.62))
        start -= sweep
    d.add(String(cx, cy - 4, str(sum(by_rule.values())), fontName="Times-Bold", fontSize=16, fillColor=INK,
                 textAnchor="middle"))
    for i, (rule, n) in enumerate(by_rule.items()):
        y = 29 * mm - i * 7 * mm
        d.add(Circle(44 * mm, y + 1.2, 1.6 * mm, fillColor=RULE_COLORS[rule], strokeColor=None))
        d.add(String(47 * mm, y, f"{rule} · {RULE_NAMES[rule]}", fontName="Helvetica", fontSize=7.5, fillColor=INK))
        d.add(String(WIDTH / 2 - 6 * mm, y, str(n), fontName="Times-Bold", fontSize=10, fillColor=INK,
                     textAnchor="end"))
    return d


def priority_bar(by_priority: dict[str, int]) -> Drawing:
    w = WIDTH / 2 - 4 * mm
    d = Drawing(w, 42 * mm)
    total = sum(by_priority.values()) or 1
    x = 0
    for p, n in by_priority.items():
        seg = w * n / total
        if n:
            d.add(Rect(x, 33 * mm, seg, 4 * mm, fillColor=PRIORITY[p][1], strokeColor=None))
        x += seg
    for i, (p, n) in enumerate(by_priority.items()):
        y = 24 * mm - i * 8 * mm
        d.add(Circle(1.6 * mm, y + 1.2, 1.6 * mm, fillColor=PRIORITY[p][1], strokeColor=None))
        d.add(String(5 * mm, y, PRIORITY[p][0], fontName="Helvetica", fontSize=8.5, fillColor=INK))
        d.add(String(w, y, str(n), fontName="Times-Bold", fontSize=10, fillColor=INK, textAnchor="end"))
        d.add(Line(0, y - 3 * mm, w, y - 3 * mm, strokeColor=LINE, strokeWidth=0.5))
    return d


def _node(d: Drawing, x: float, y: float, role: str, ident: str, meta: str, color, device: str = "") -> None:
    d.add(String(x, y + 9 * mm, role.upper(), fontName="Helvetica-Bold", fontSize=6, fillColor=DARK_MUTED,
                 textAnchor="middle"))
    d.add(Circle(x, y + 3 * mm, 2.6 * mm, fillColor=DARK, strokeColor=color, strokeWidth=1.2))
    d.add(Circle(x, y + 3 * mm, 1.7 * mm, fillColor=color, strokeColor=None))
    d.add(String(x, y - 2.5 * mm, ident, fontName="Times-Bold", fontSize=8.5, fillColor=colors.white,
                 textAnchor="middle"))
    if meta:
        d.add(String(x, y - 6 * mm, meta, fontName="Helvetica", fontSize=6.5, fillColor=DARK_MUTED,
                     textAnchor="middle"))
    if device:
        d.add(String(x, y - 9.5 * mm, device, fontName="Helvetica", fontSize=6, fillColor=TEAL, textAnchor="middle"))


def _arrow(d: Drawing, x1: float, x2: float, y: float, top: str, bottom: str) -> None:
    d.add(Line(x1, y, x2 - 2 * mm, y, strokeColor=CHAIN, strokeWidth=1.3))
    d.add(Circle(x1, y, 0.9 * mm, fillColor=CHAIN, strokeColor=None))
    d.add(Polygon([x2 - 2.4 * mm, y + 1.3 * mm, x2, y, x2 - 2.4 * mm, y - 1.3 * mm], fillColor=CHAIN,
                  strokeColor=None))
    mid = (x1 + x2) / 2
    d.add(String(mid, y + 2.2 * mm, top, fontName="Times-Bold", fontSize=7, fillColor=colors.HexColor("#ffd65c"),
                 textAnchor="middle"))
    for i, part in enumerate(bottom.split(" · ")):
        d.add(String(mid, y - (4 + 2.6 * i) * mm, part, fontName="Helvetica", fontSize=5.6, fillColor=DARK_MUTED,
                     textAnchor="middle"))


def path_drawing(alert: dict, txs: list[dict]) -> Drawing:
    """The suspicious path dot by dot on a dark panel (same idea as the alert page)."""
    if alert["rule"] == "R3" and alert.get("details", {}).get("path"):
        path = alert["details"]["path"]
        h = 32 * mm
        d = Drawing(WIDTH, h)
        d.add(Rect(0, 0, WIDTH, h, rx=2 * mm, ry=2 * mm, fillColor=DARK, strokeColor=None))
        by_sender = {t["sender_account"]: t for t in txs}
        step = (WIDTH - 20 * mm) / max(len(path) - 1, 1)
        y = 15 * mm
        for i, account in enumerate(path):
            x = 10 * mm + i * step
            role = "Origin" if i == 0 else "Final" if i == len(path) - 1 else f"Mule {i}"
            color = ACCOUNT if i == 0 else FLAG if i == len(path) - 1 else CHAIN
            sent = by_sender.get(account)
            city = (sent or next((t for t in txs if t.get("receiver_account") == account), {})).get("location", "")
            _node(d, x, y, role, account, city or "", color, sent["device_id"] if sent else "")
            if sent and i < len(path) - 1:
                _arrow(d, x + 5 * mm, x + step - 5 * mm, y + 3 * mm, f"{sent['amount']:,.0f} MAD",
                       f"{sent['transaction_id']} · {sent['timestamp']:%d %b %H:%M}")
        return d

    # R1 / R2: every account linked to the shared device or the common beneficiary.
    hub = (alert["entities"].get("devices") or alert["entities"].get("beneficiaries") or ["?"])[0]
    hub_role, hub_color = ("Shared device", TEAL) if alert["rule"] == "R1" else ("Beneficiary", FLAG)
    rows = len(txs)
    row_h = 11 * mm
    h = max(rows * row_h + 8 * mm, 30 * mm)
    d = Drawing(WIDTH, h)
    d.add(Rect(0, 0, WIDTH, h, rx=2 * mm, ry=2 * mm, fillColor=DARK, strokeColor=None))
    hub_x, hub_y = WIDTH - 28 * mm, h / 2 - 3 * mm
    _node(d, hub_x, hub_y, hub_role, hub, "", hub_color)
    for i, t in enumerate(txs):
        y = h - 9 * mm - i * row_h
        x = 14 * mm
        d.add(Circle(x, y, 1.8 * mm, fillColor=ACCOUNT, strokeColor=None))
        d.add(String(x + 4 * mm, y - 1 * mm, t["sender_account"], fontName="Times-Bold", fontSize=8.5,
                     fillColor=colors.white))
        d.add(String(x + 4 * mm, y - 4.5 * mm, t.get("location") or "", fontName="Helvetica", fontSize=6,
                     fillColor=DARK_MUTED))
        x1, x2 = x + 22 * mm, hub_x - 6 * mm
        d.add(Line(x1, y, x2, hub_y + 3 * mm, strokeColor=CHAIN, strokeWidth=1))
        label = f"{t['amount']:,.0f} MAD · {t['transaction_id']} · {t['timestamp']:%d %b %H:%M}"
        d.add(String(x1 + 2 * mm, y + (1.5 * mm if y >= hub_y + 3 * mm else -3.5 * mm), label, fontName="Helvetica", fontSize=6, fillColor=DARK_MUTED))
    return d


# -- Pages -------------------------------------------------------------------------------------------------------
def _badge(priority: str) -> str:
    label, fg, bg = PRIORITY[priority]
    return f'<font color="{fg.hexval().replace("0x", "#")}" backColor="{bg.hexval().replace("0x", "#")}"><b> {label} </b></font>'


def _filters_text(f: dict) -> str:
    parts = []
    parts.append("Rules: " + (", ".join(f.get("rules") or []) or "all"))
    parts.append("Priorities: " + (", ".join(p.capitalize() for p in f.get("priorities") or []) or "all"))
    if f.get("start") or f.get("end"):
        s = f"{f['start']:%d %b %Y}" if f.get("start") else "…"
        e = f"{f['end']:%d %b %Y}" if f.get("end") else "…"
        parts.append(f"Period: {s} – {e}")
    else:
        parts.append("Period: all")
    return " · ".join(parts)


def _table(rows: list[list], widths: list[float], header=True) -> Table:
    t = Table(rows, colWidths=widths, repeatRows=1 if header else 0)
    style = [("FONT", (0, 0), (-1, -1), "Helvetica", 7.5), ("TEXTCOLOR", (0, 0), (-1, -1), INK),
             ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LINEBELOW", (0, 0), (-1, -1), 0.4, LINE),
             ("TOPPADDING", (0, 0), (-1, -1), 3.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5)]
    if header:
        style += [("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 7), ("TEXTCOLOR", (0, 0), (-1, 0), MUTED),
                  ("LINEBELOW", (0, 0), (-1, 0), 0.8, LINE)]
    t.setStyle(TableStyle(style))
    return t


def _cover(ctx: ReportContext) -> list:
    o, run = ctx.overview, ctx.run
    story = [Spacer(1, 30 * mm), Paragraph("Fraud analysis report", S["h1"]), Spacer(1, 2 * mm)]
    when = (run.get("finished_at") or run["started_at"]) if run else None
    sub = (f"Analysis {run['run_id']} · {when:%d %B %Y %H:%M} · run by {run.get('triggered_by', '?')}"
           if run else "No analysis has been run yet")
    story += [Paragraph(sub, _style("sub", 11, color=MUTED)), Spacer(1, 8 * mm)]
    period = f"{o['first']:%d %b} – {o['last']:%d %b %Y}" if o.get("first") else "–"
    info = [["Data period", period], ["Transactions examined", f"{o['transactions']:,}"],
            ["Filters", Paragraph(_filters_text(ctx.filters), S["cell"])],
            ["Alerts in this report", str(len(ctx.alerts))],
            ["Generated", f"{ctx.generated_at:%d %B %Y %H:%M} by {ctx.generated_by}"]]
    t = Table(info, colWidths=[45 * mm, WIDTH - 45 * mm])
    t.setStyle(TableStyle([("FONT", (0, 0), (0, -1), "Helvetica-Bold", 8.5), ("FONT", (1, 0), (1, -1), "Helvetica", 9),
                           ("TEXTCOLOR", (0, 0), (0, -1), MUTED), ("TEXTCOLOR", (1, 0), (1, -1), INK),
                           ("LINEBELOW", (0, 0), (-1, -1), 0.4, LINE), ("TOPPADDING", (0, 0), (-1, -1), 6),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 6), ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
    story += [t, Spacer(1, 10 * mm)]

    by_rule = {r: sum(a["rule"] == r for a in ctx.alerts) for r in ("R1", "R2", "R3")}
    by_priority = {p: sum(a["priority"] == p for a in ctx.alerts) for p in ("high", "medium", "low")}
    accounts = {acc for a in ctx.alerts for acc in a["entities"].get("accounts", [])}
    tx_ids = {t for a in ctx.alerts for t in a["entities"].get("transactions", [])}
    amount = sum(ctx.transactions[t]["amount"] for t in tx_ids if t in ctx.transactions)
    story += [Paragraph("Summary", S["h2"]),
              KpiRow([("Transactions", f"{o['transactions']:,}", f"{o['customers']} customers", BLUE),
                      ("Volume", f"{o['volume'] / 1e6:.2f} M", "MAD, failed excluded", TEAL),
                      ("Alerts", str(len(ctx.alerts)), "in this report", YELLOW),
                      ("High priority", str(by_priority["high"]), "to review first", ORANGE),
                      ("Accounts involved", str(len(accounts)), f"{amount:,.0f} MAD under alert", VIOLET)]),
              Spacer(1, 8 * mm)]
    charts = Table([[Paragraph("Alerts by rule", S["h3"]), Paragraph("By priority", S["h3"])],
                    [donut(by_rule), priority_bar(by_priority)]], colWidths=[WIDTH / 2, WIDTH / 2])
    charts.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
    story += [charts, Spacer(1, 6 * mm)]

    rows = [["Alert", "Priority", "Rule", "Summary"]]
    for a in ctx.alerts:
        rows.append([a["alert_id"], Paragraph(_badge(a["priority"]), S["cell"]), a["rule"],
                     Paragraph(a["description"].split(". ")[0].rstrip(".") + ".", S["cell"])])
    story += [CondPageBreak(40 * mm), Paragraph("Alerts at a glance", S["h2"]),
              _table(rows, [17 * mm, 17 * mm, 11 * mm, WIDTH - 45 * mm])]
    return story


def _alert_sheet(alert: dict, ctx: ReportContext) -> list:
    txs = sorted((ctx.transactions[t] for t in alert["entities"].get("transactions", []) if t in ctx.transactions),
                 key=lambda t: t["timestamp"])
    d = alert.get("details", {})
    window = ""
    if d.get("window_start"):
        window = f"{d['window_start']:%d %b %Y %H:%M} → {d['window_end']:%d %b %H:%M}"
    seen = alert.get("times_detected", 1)
    head = [Paragraph(f"{alert['alert_id']} · {RULE_NAMES[alert['rule']]} &nbsp;{_badge(alert['priority'])}", S["h2"]),
            Paragraph(f"{alert['rule']} · {window} · first raised in {alert['run_id']}"
                      + (f" · detected {seen} times" if seen > 1 else ""), S["muted"]),
            Spacer(1, 4 * mm), path_drawing(alert, txs), Spacer(1, 5 * mm)]

    entities = []
    for key, title in (("accounts", "Accounts"), ("devices", "Devices"), ("beneficiaries", "Beneficiaries")):
        if alert["entities"].get(key):
            entities.append(Paragraph(f"<b>{title}</b>: " + ", ".join(alert["entities"][key]), S["cell"]))
    facts = []
    if "threshold" in d:
        facts.append(f"Threshold: {d['threshold']}")
    if "total_amount" in d:
        facts.append(f"Total: {d['total_amount']:,.2f} MAD")
    why = [Paragraph("Why this alert", S["h3"]), Paragraph(alert["description"], S["body"])]
    if facts:
        why.append(Paragraph(" · ".join(facts), S["muted"]))
    side = [Paragraph("Entities involved", S["h3"]), *entities]
    two = Table([[why, side]], colWidths=[WIDTH * 0.6, WIDTH * 0.4])
    two.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (0, 0), 0),
                             ("LEFTPADDING", (1, 0), (1, 0), 6 * mm), ("LINEBEFORE", (1, 0), (1, 0), 0.5, LINE)]))

    rows = [["Transaction", "Date", "From", "To", "Device", "Amount (MAD)", "Status", "City"]]
    for t in txs:
        rows.append([t["transaction_id"], f"{t['timestamp']:%d %b %H:%M}", t["sender_account"],
                     t.get("receiver_account") or t.get("beneficiary_id") or "–", t["device_id"],
                     f"{t['amount']:,.2f}", t["status"], t.get("location") or "–"])
    table = _table(rows, [20 * mm, 22 * mm, 18 * mm, 18 * mm, 18 * mm, 24 * mm, 20 * mm, WIDTH - 140 * mm])
    table.setStyle(TableStyle([("ALIGN", (5, 0), (5, -1), "RIGHT")]))
    return [*head, two, Spacer(1, 6 * mm), Paragraph("Transactions", S["h3"]), table]


def _appendix(ctx: ReportContext) -> list:
    th = {"r1": 3, "r1d": 30, "r2": 3, "r2h": 24, "r3": 3, "r3h": 24, **ctx.thresholds}
    story = [PageBreak(), Paragraph("Appendix: detection rules", S["h2"]),
             Paragraph("An alert flags a potentially suspicious behaviour, it does not prove fraud. "
                       "Priorities: low when the threshold is just reached, medium above it, high for a transfer "
                       "chain of 4 or more or when the same entities appear in alerts of another rule.", S["body"]),
             Spacer(1, 5 * mm)]
    rows = [["Rule", "Criterion"]]
    for r in ("R1", "R2", "R3"):
        rows.append([Paragraph(f"<b>{r}</b> · {RULE_NAMES[r]}", S["cell"]), Paragraph(RULE_TEXT[r].format(**th), S["cell"])])
    story.append(_table(rows, [40 * mm, WIDTH - 40 * mm]))
    story += [Spacer(1, 5 * mm), Paragraph("Data stored in MongoDB, links analysed in Neo4j. "
                                           "All figures are computed from fictitious transactions.", S["muted"])]
    return story


def _decorate(ctx: ReportContext):
    def first(canvas, doc):
        canvas.saveState()
        canvas.setFillColor(NAVY)
        canvas.rect(0, PAGE_H - 34 * mm, PAGE_W, 34 * mm, stroke=0, fill=1)
        x, y = MARGIN, PAGE_H - 18 * mm
        canvas.setStrokeColor(colors.white)
        canvas.setLineWidth(1)
        canvas.line(x + 2 * mm, y, x + 9 * mm, y + 4 * mm)
        canvas.line(x + 2 * mm, y, x + 9 * mm, y - 4 * mm)
        canvas.line(x + 9 * mm, y + 4 * mm, x + 9 * mm, y - 4 * mm)
        for (dx, dy), col in (((2, 0), YELLOW), ((9, 4), ACCOUNT), ((9, -4), TEAL)):
            canvas.setFillColor(col)
            canvas.circle(x + dx * mm, y + dy * mm, 1.8 * mm, stroke=0, fill=1)
        canvas.setFillColor(colors.white)
        canvas.setFont("Helvetica-Bold", 16)
        canvas.drawString(x + 14 * mm, y - 2.2 * mm, APP_NAME)
        canvas.setFont("Helvetica", 8.5)
        canvas.setFillColor(DARK_MUTED)
        canvas.drawRightString(PAGE_W - MARGIN, y - 1.5 * mm, "Financial fraud analysis platform · Confidential")
        canvas.setFillColor(YELLOW)
        canvas.rect(0, PAGE_H - 35 * mm, PAGE_W, 1 * mm, stroke=0, fill=1)
        _footer(canvas, doc)
        canvas.restoreState()

    def later(canvas, doc):
        canvas.saveState()
        canvas.setFillColor(NAVY)
        canvas.rect(0, PAGE_H - 4 * mm, PAGE_W, 4 * mm, stroke=0, fill=1)
        canvas.setFont("Helvetica-Bold", 8)
        canvas.setFillColor(NAVY)
        run = ctx.run["run_id"] if ctx.run else ""
        canvas.drawString(MARGIN, PAGE_H - 11 * mm, f"{APP_NAME} · Fraud analysis report {run}")
        _footer(canvas, doc)
        canvas.restoreState()

    def _footer(canvas, doc):
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(MUTED)
        canvas.drawString(MARGIN, 10 * mm, f"Generated {ctx.generated_at:%d %b %Y %H:%M} by {ctx.generated_by}")
        canvas.drawRightString(PAGE_W - MARGIN, 10 * mm, f"Page {doc.page}")

    return first, later


def build_pdf(ctx: ReportContext) -> bytes:
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=MARGIN, rightMargin=MARGIN, topMargin=18 * mm,
                            bottomMargin=18 * mm, title="Fraud analysis report", author=ctx.generated_by,
                            subject=ctx.run["run_id"] if ctx.run else "")
    story = _cover(ctx)
    if ctx.alerts:
        for alert in ctx.alerts:  # one sheet per alert
            story += [PageBreak(), *_alert_sheet(alert, ctx)]
    story += _appendix(ctx)
    first, later = _decorate(ctx)
    doc.build(story, onFirstPage=first, onLaterPages=later)
    return buffer.getvalue()
