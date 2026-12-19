"""R2 - Common beneficiary.

Criterion: at least N distinct accounts send a transfer to the same beneficiary within
H hours (default 3 accounts, 24 hours). Failed transfers are ignored (no money moved).
Payments to merchants are not considered: many customers paying the same shop is normal.
"""

from __future__ import annotations

from datetime import timedelta

from neo4j import Driver

from rules.base import Detection, RuleSettings, dense_windows, to_datetime, unique

CODE = "R2"

QUERY = """
MATCH (a:Account)-[:SENT]->(t:Transaction {transaction_type: 'transfer'})-[:TO_BENEFICIARY]->(b:Beneficiary)
WHERE t.status <> 'failed'
WITH b, collect({account: a.account_id, transaction: t.transaction_id, ts: t.timestamp, amount: t.amount}) AS transfers
WHERE size(apoc_free_distinct(transfers)) >= $min_senders
RETURN b.beneficiary_id AS beneficiary, transfers
""".replace(
    # Count distinct senders without APOC (Neo4j Community has no APOC by default).
    "size(apoc_free_distinct(transfers))",
    "size(reduce(s = [], x IN transfers | CASE WHEN x.account IN s THEN s ELSE s + x.account END))",
)


def detect(driver: Driver, settings: RuleSettings = RuleSettings(), database: str = "neo4j") -> list[Detection]:
    records, _, _ = driver.execute_query(QUERY, min_senders=settings.r2_min_senders, database_=database)
    detections = []
    for r in records:
        beneficiary = r["beneficiary"]
        transfers = [dict(t, ts=to_datetime(t["ts"])) for t in r["transfers"]]
        for cluster in dense_windows(transfers, lambda t: t["ts"], lambda t: t["account"],
                                     timedelta(hours=settings.r2_window_hours), settings.r2_min_senders):
            senders = unique(t["account"] for t in cluster)
            total = round(sum(t["amount"] for t in cluster), 2)
            start, end = cluster[0]["ts"], cluster[-1]["ts"]
            hours = (end - start).total_seconds() / 3600
            detections.append(Detection(
                rule=CODE,
                signature=f"{CODE}:{beneficiary}:{cluster[0]['transaction']}",
                description=(f"{len(senders)} different accounts ({', '.join(senders)}) sent {total:,.2f} MAD "
                             f"to beneficiary {beneficiary} within {hours:.1f} hours "
                             f"({start:%Y-%m-%d %H:%M} to {end:%Y-%m-%d %H:%M})."),
                size=len(senders),
                accounts=senders,
                beneficiaries=[beneficiary],
                transactions=[t["transaction"] for t in cluster],
                details={"window_start": start, "window_end": end, "total_amount": total,
                         "threshold": settings.r2_min_senders},
            ))
    return detections
