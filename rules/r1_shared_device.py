"""R1 - Shared device.

Criterion: a personal device (web or mobile; ATMs and branch terminals are shared by
nature) used by at least N distinct accounts within D days (default 3 accounts, 30 days).
All statuses count: even a failed attempt shows that the account was used on the device.
"""

from __future__ import annotations

from datetime import timedelta

from neo4j import Driver

from rules.base import Detection, RuleSettings, dense_windows, to_datetime, unique

CODE = "R1"

# Candidates: personal devices used by enough distinct accounts over the whole period
# (fast thanks to the USED_DEVICE shortcut), with the detail of each use.
QUERY = """
MATCH (a:Account)-[:USED_DEVICE]->(d:Device {kind: 'personal'})
WITH d, count(DISTINCT a) AS accounts
WHERE accounts >= $min_accounts
MATCH (a:Account)-[:SENT]->(t:Transaction)-[:VIA_DEVICE]->(d)
RETURN d.device_id AS device, a.account_id AS account, t.transaction_id AS transaction, t.timestamp AS ts
ORDER BY device, ts
"""


def detect(driver: Driver, settings: RuleSettings = RuleSettings(), database: str = "neo4j") -> list[Detection]:
    records, _, _ = driver.execute_query(QUERY, min_accounts=settings.r1_min_accounts, database_=database)
    uses_by_device: dict[str, list[dict]] = {}
    for r in records:
        uses_by_device.setdefault(r["device"], []).append(
            {"account": r["account"], "transaction": r["transaction"], "ts": to_datetime(r["ts"])})

    detections = []
    for device, uses in uses_by_device.items():
        for cluster in dense_windows(uses, lambda u: u["ts"], lambda u: u["account"],
                                     timedelta(days=settings.r1_window_days), settings.r1_min_accounts):
            accounts = unique(u["account"] for u in cluster)
            start, end = cluster[0]["ts"], cluster[-1]["ts"]
            detections.append(Detection(
                rule=CODE,
                signature=f"{CODE}:{device}:{cluster[0]['transaction']}",
                description=(f"Device {device} was used by {len(accounts)} different accounts "
                             f"({', '.join(accounts)}) between {start:%Y-%m-%d %H:%M} and {end:%Y-%m-%d %H:%M}. "
                             f"A personal phone or computer is normally used by a single customer."),
                size=len(accounts),
                accounts=accounts,
                devices=[device],
                transactions=[u["transaction"] for u in cluster],
                details={"window_start": start, "window_end": end, "threshold": settings.r1_min_accounts},
            ))
    return detections
