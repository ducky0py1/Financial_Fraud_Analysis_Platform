"""PDF report built from a small hand-made context (no database needed)."""

from datetime import datetime

from reports.pdf_report import ReportContext, build_pdf

T = datetime(2026, 11, 20, 15, 0)


def _tx(i, sender, receiver, amount):
    return {"transaction_id": f"TRX{i:04d}", "sender_account": sender, "receiver_account": receiver,
            "beneficiary_id": "BEN" + receiver[3:], "device_id": f"DEV{i:03d}", "amount": amount, "currency": "MAD",
            "timestamp": T.replace(hour=15 + i), "transaction_type": "transfer", "status": "completed",
            "location": "Rabat"}


def _context(alerts):
    txs = {t["transaction_id"]: t for t in (_tx(1, "ACC001", "ACC002", 900.0), _tx(2, "ACC002", "ACC003", 850.0),
                                            _tx(3, "ACC003", "ACC004", 800.0))}
    overview = {"transactions": 3, "volume": 2550.0, "customers": 3, "first": T, "last": T}
    run = {"run_id": "RUN001", "started_at": T, "finished_at": T, "triggered_by": "Zaineb LAAROUSSI"}
    return ReportContext(generated_by="Zaineb LAAROUSSI", run=run, alerts=alerts, transactions=txs,
                         overview=overview, filters={"rules": ["R3"], "priorities": None, "start": None, "end": None})


def test_report_with_a_chain_alert_is_a_pdf():
    alert = {"alert_id": "ALT0001", "run_id": "RUN001", "rule": "R3", "priority": "medium",
             "description": "Money moved through 3 successive transfers in 2.0 hours.",
             "entities": {"accounts": ["ACC001", "ACC002", "ACC003", "ACC004"],
                          "transactions": ["TRX0001", "TRX0002", "TRX0003"]},
             "details": {"path": ["ACC001", "ACC002", "ACC003", "ACC004"], "amounts": [900.0, 850.0, 800.0],
                         "window_start": T, "window_end": T, "threshold": 3}}
    pdf = build_pdf(_context([alert]))
    assert pdf.startswith(b"%PDF")
    assert len(pdf) > 5000


def test_report_without_alerts_still_builds():
    pdf = build_pdf(_context([]))
    assert pdf.startswith(b"%PDF") and len(pdf) > 2000
