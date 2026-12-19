"""Data access for the Streamlit pages (no Streamlit code here, so it can be tested)."""

from __future__ import annotations

from datetime import datetime

from neo4j import Driver
from pymongo.database import Database

from mongo import aggregations
from mongo.collections import ALERTS, ANALYSIS_RUNS
from mongo.schema import TRANSACTIONS
from rules.base import to_datetime

PRIORITY_ORDER = {"high": 0, "medium": 1, "low": 2}


# -- Overview -----------------------------------------------------------------------------------------------------
def overview(db: Database) -> dict:
    tx = db[TRANSACTIONS]
    totals = next(tx.aggregate([
        {"$group": {"_id": None, "count": {"$sum": 1},
                    "volume": {"$sum": {"$cond": [{"$eq": ["$status", "failed"]}, 0, "$amount"]}},
                    "customers": {"$addToSet": "$sender_account"},
                    "first": {"$min": "$timestamp"}, "last": {"$max": "$timestamp"}}},
    ]), None) or {"count": 0, "volume": 0, "customers": [], "first": None, "last": None}

    alerts = list(db[ALERTS].find({}, {"_id": 0, "priority": 1, "rule": 1, "entities": 1, "run_id": 1}))
    flagged_tx = {t for a in alerts for t in a["entities"].get("transactions", [])}
    flagged_accounts = {acc for a in alerts for acc in a["entities"].get("accounts", [])}
    under_alert = next(tx.aggregate([
        {"$match": {"transaction_id": {"$in": list(flagged_tx)}}},
        {"$group": {"_id": None, "amount": {"$sum": "$amount"}}},
    ]), {"amount": 0})["amount"] if flagged_tx else 0
    run = last_run(db)
    return {
        "transactions": totals["count"],
        "volume": totals["volume"],
        "customers": len(totals["customers"]),
        "first": totals["first"],
        "last": totals["last"],
        "alerts": len(alerts),
        "new_alerts": run.get("new_alerts", 0) if run else 0,
        "high": sum(a["priority"] == "high" for a in alerts),
        "by_priority": {p: sum(a["priority"] == p for a in alerts) for p in ("high", "medium", "low")},
        "by_rule": {r: sum(a["rule"] == r for a in alerts) for r in ("R1", "R2", "R3")},
        "accounts_flagged": len(flagged_accounts),
        "accounts_total": len(set(tx.distinct("sender_account")) | set(tx.distinct("receiver_account"))),
        "amount_under_alert": under_alert,
        "last_run": run,
    }


def daily_activity(db: Database) -> list[dict]:
    return aggregations.run(db, "transactions_per_day")


def last_run(db: Database) -> dict | None:
    return db[ANALYSIS_RUNS].find_one({}, {"_id": 0}, sort=[("run_id", -1)])


def graph_transaction_count(driver: Driver, database: str) -> int:
    records, _, _ = driver.execute_query("MATCH (t:Transaction) RETURN count(t) AS c", database_=database)
    return records[0]["c"]


# -- Alerts -------------------------------------------------------------------------------------------------------
def list_alerts(db: Database, rules: list[str] | None = None, priorities: list[str] | None = None,
                start: datetime | None = None, end: datetime | None = None) -> list[dict]:
    """Alerts filtered by rule, priority and activity period (the time window of the suspicious behaviour)."""
    query: dict = {}
    if rules:
        query["rule"] = {"$in": rules}
    if priorities:
        query["priority"] = {"$in": priorities}
    window: dict = {}
    if start:
        window["$gte"] = start
    if end:
        window["$lte"] = end
    if window:
        query["details.window_start"] = window
    alerts = list(db[ALERTS].find(query, {"_id": 0}))
    return sorted(alerts, key=lambda a: (PRIORITY_ORDER.get(a["priority"], 9), a["alert_id"]))


def get_alert(db: Database, alert_id: str) -> dict | None:
    return db[ALERTS].find_one({"alert_id": alert_id}, {"_id": 0})


def transactions(db: Database, ids: list[str]) -> list[dict]:
    docs = list(db[TRANSACTIONS].find({"transaction_id": {"$in": ids}}, {"_id": 0}))
    return sorted(docs, key=lambda d: d["timestamp"])


def runs(db: Database) -> list[dict]:
    return list(db[ANALYSIS_RUNS].find({}, {"_id": 0}).sort("run_id", -1))


# -- Graph --------------------------------------------------------------------------------------------------------
NETWORK_QUERY = """
MATCH (a:Account)-[:SENT]->(t:Transaction)
OPTIONAL MATCH (t)-[:RECEIVED_BY]->(r:Account)
OPTIONAL MATCH (t)-[:TO_BENEFICIARY]->(b:Beneficiary)
MATCH (t)-[:VIA_DEVICE]->(d:Device)
RETURN a.account_id AS sender, r.account_id AS receiver, b.beneficiary_id AS beneficiary,
       d.device_id AS device, d.kind AS device_kind, t.transaction_id AS tx, t.transaction_type AS type,
       t.amount AS amount, t.timestamp AS ts
"""


def network(driver: Driver, database: str, transaction_ids: list[str] | None = None) -> dict:
    """Nodes and links of the entity network (accounts, devices, merchants).

    Transfers link two accounts; payments link an account to a merchant; every
    operation links the account to the device used. With transaction_ids, only
    those transactions are drawn (the subgraph of one alert).
    """
    query = NETWORK_QUERY
    params = {}
    if transaction_ids is not None:
        query = query.replace("MATCH (a:Account)-[:SENT]->(t:Transaction)",
                              "MATCH (a:Account)-[:SENT]->(t:Transaction) WHERE t.transaction_id IN $ids")
        params["ids"] = transaction_ids
    records, _, _ = driver.execute_query(query, params, database_=database)
    nodes: dict[str, dict] = {}
    edges: dict[tuple, dict] = {}

    def node(node_id: str, kind: str) -> None:
        nodes.setdefault(node_id, {"id": node_id, "kind": kind, "transactions": 0})
        nodes[node_id]["transactions"] += 1

    def edge(a: str, b: str, kind: str, r) -> None:
        key = (a, b, kind)
        e = edges.setdefault(key, {"source": a, "target": b, "kind": kind, "transactions": [], "amount": 0.0})
        e["transactions"].append(r["tx"])
        e["amount"] += r["amount"] or 0

    for r in records:
        node(r["sender"], "account")
        device_kind = r["device_kind"] or "personal"
        node(r["device"], "device" if device_kind == "personal" else "atm")
        edge(r["sender"], r["device"], "device", r)
        if r["type"] == "transfer" and r["receiver"]:
            node(r["receiver"], "account")
            edge(r["sender"], r["receiver"], "transfer", r)
        elif r["type"] == "payment" and r["beneficiary"]:
            node(r["beneficiary"], "merchant")
            edge(r["sender"], r["beneficiary"], "payment", r)
    return {"nodes": list(nodes.values()), "edges": list(edges.values())}


def flagged_entities(db: Database) -> dict:
    """Accounts, devices and transactions involved in at least one alert, with the best priority."""
    flagged: dict[str, str] = {}
    tx: set[str] = set()
    for a in db[ALERTS].find({}, {"_id": 0, "priority": 1, "entities": 1}):
        for key in ("accounts", "devices", "beneficiaries"):
            for entity in a["entities"].get(key, []):
                current = flagged.get(entity)
                if current is None or PRIORITY_ORDER[a["priority"]] < PRIORITY_ORDER[current]:
                    flagged[entity] = a["priority"]
        tx.update(a["entities"].get("transactions", []))
    return {"entities": flagged, "transactions": tx}


def window_text(alert: dict) -> tuple[datetime | None, datetime | None]:
    d = alert.get("details", {})
    start, end = d.get("window_start"), d.get("window_end")
    return (to_datetime(start) if start else None, to_datetime(end) if end else None)


def report_context(db: Database, generated_by: str, rules=None, priorities=None, start=None, end=None):
    """Everything the PDF report needs, with the same filters as the Alerts page."""
    from reports.pdf_report import ReportContext

    alerts = list_alerts(db, rules, priorities, start, end)
    ids = sorted({t for a in alerts for t in a["entities"].get("transactions", [])})
    txs = {t["transaction_id"]: t for t in transactions(db, ids)}
    run = last_run(db)
    t = (run or {}).get("thresholds") or {}
    thresholds = {k: v for k, v in {"r1": t.get("r1_min_accounts"), "r1d": t.get("r1_window_days"),
                                    "r2": t.get("r2_min_senders"), "r2h": t.get("r2_window_hours"),
                                    "r3": t.get("r3_min_transfers"), "r3h": t.get("r3_window_hours")}.items()
                  if v is not None}
    return ReportContext(generated_by=generated_by, run=run, alerts=alerts, transactions=txs,
                         thresholds=thresholds,
                         overview=overview(db),
                         filters={"rules": rules, "priorities": priorities, "start": start, "end": end})
