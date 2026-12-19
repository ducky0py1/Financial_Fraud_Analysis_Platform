"""R3 - Transfer chain.

Criterion: at least N successive transfers A -> B -> C -> D, each one later than the
previous one, all within H hours (default 3 transfers, 24 hours). Found by a graph
traversal (quantified path pattern). Only the longest chains are reported: a chain of
5 transfers gives one alert, not also its sub-chains of 3 and 4.
"""

from __future__ import annotations

from neo4j import Driver

from rules.base import Detection, RuleSettings, to_datetime

CODE = "R3"

QUERY = """
MATCH p = (first:Account)
          ((x:Account)-[:SENT]->(t:Transaction)-[:RECEIVED_BY]->(y:Account)
             WHERE t.transaction_type = 'transfer' AND t.status <> 'failed'){%d,%d}
          (last:Account)
WHERE all(i IN range(0, size(t) - 2) WHERE t[i].timestamp < t[i + 1].timestamp)
  AND t[size(t) - 1].timestamp <= t[0].timestamp + duration({hours: $window_hours})
  AND size(apoc_free_distinct_accounts) = size(t) + 1
RETURN [a IN nodes(p) WHERE a:Account | a.account_id] AS accounts,
       [tx IN t | tx.transaction_id] AS transactions,
       [tx IN t | tx.amount] AS amounts,
       [tx IN t | tx.timestamp] AS timestamps
"""
# The chain must not loop back to an account already visited.
QUERY = QUERY.replace(
    "size(apoc_free_distinct_accounts)",
    "size(reduce(s = [], a IN [n IN nodes(p) WHERE n:Account] | CASE WHEN a IN s THEN s ELSE s + a END))",
)


def _is_sub_chain(short: list[str], long: list[str]) -> bool:
    n = len(short)
    return len(long) > n and any(long[i:i + n] == short for i in range(len(long) - n + 1))


def detect(driver: Driver, settings: RuleSettings = RuleSettings(), database: str = "neo4j") -> list[Detection]:
    query = QUERY % (settings.r3_min_transfers, settings.r3_max_transfers)
    records, _, _ = driver.execute_query(query, window_hours=settings.r3_window_hours, database_=database)
    chains = [r.data() for r in records]
    maximal = [c for c in chains
               if not any(_is_sub_chain(c["transactions"], other["transactions"]) for other in chains)]

    detections = []
    for c in sorted(maximal, key=lambda c: c["transactions"]):
        start, end = to_datetime(c["timestamps"][0]), to_datetime(c["timestamps"][-1])
        hours = (end - start).total_seconds() / 3600
        amounts = ", ".join(f"{a:,.2f}" for a in c["amounts"])
        detections.append(Detection(
            rule=CODE,
            signature=f"{CODE}:{'-'.join(c['transactions'])}",
            description=(f"Money moved through {len(c['transactions'])} successive transfers in {hours:.1f} hours: "
                         f"{' -> '.join(c['accounts'])} (amounts {amounts} MAD). "
                         f"Fast pass-through between accounts is typical of layering."),
            size=len(c["transactions"]),
            accounts=c["accounts"],
            transactions=c["transactions"],
            details={"path": c["accounts"], "amounts": c["amounts"], "window_start": start, "window_end": end,
                     "threshold": settings.r3_min_transfers},
        ))
    return detections
