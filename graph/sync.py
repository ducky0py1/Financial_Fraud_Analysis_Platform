"""Projection of MongoDB transactions into the Neo4j graph (one-way sync MongoDB -> Neo4j).

The projection is idempotent: projecting the same transaction twice, or
projecting it again after a change, leaves exactly one Transaction node with
up-to-date relationships. It can therefore be used both for the initial load
(all transactions) and, in sprint 3, after each create / update in MongoDB.
"""

from __future__ import annotations

from dataclasses import dataclass

from neo4j import Driver
from pymongo.database import Database

from graph.schema import NODE_KEYS, apply_schema
from mongo.schema import TRANSACTIONS

# ATMs and branch terminals are shared by nature; rule R1 only looks at personal devices.
DEVICE_KINDS = {"atm": "atm", "branch": "branch", "web": "personal", "mobile": "personal"}

TRANSACTION_PROPERTIES = ("amount", "currency", "timestamp", "transaction_type", "status", "channel", "location")

# 1. Remember the previous sender of transactions being re-projected, then drop their old relationships.
_DETACH_OLD = """
UNWIND $ids AS id
MATCH (t:Transaction {transaction_id: id})
OPTIONAL MATCH (old:Account)-[:SENT]->(t)
WITH t, collect(DISTINCT old.account_id) AS previous_senders
OPTIONAL MATCH (t)-[r]-()
DELETE r
WITH previous_senders
UNWIND previous_senders AS acc
RETURN collect(DISTINCT acc) AS accounts
"""

# 2. Create / update the nodes and relationships of each transaction.
_UPSERT = """
UNWIND $rows AS row
MERGE (t:Transaction {transaction_id: row.transaction_id})
SET t += row.props
MERGE (s:Account {account_id: row.sender_account})
MERGE (s)-[:SENT]->(t)
MERGE (d:Device {device_id: row.device_id})
SET d.kind = row.device_kind
MERGE (t)-[:VIA_DEVICE]->(d)
FOREACH (_ IN CASE WHEN row.receiver_account IS NULL THEN [] ELSE [1] END |
    MERGE (r:Account {account_id: row.receiver_account})
    MERGE (t)-[:RECEIVED_BY]->(r))
FOREACH (_ IN CASE WHEN row.beneficiary_id IS NULL THEN [] ELSE [1] END |
    MERGE (b:Beneficiary {beneficiary_id: row.beneficiary_id})
    MERGE (t)-[:TO_BENEFICIARY]->(b))
"""

# 3. Rebuild the Account-[:USED_DEVICE]->Device shortcut of the accounts concerned.
_REFRESH_USED_DEVICE = """
UNWIND $accounts AS acc
MATCH (a:Account {account_id: acc})
OPTIONAL MATCH (a)-[u:USED_DEVICE]->()
DELETE u
WITH DISTINCT a
MATCH (a)-[:SENT]->(t:Transaction)-[:VIA_DEVICE]->(d:Device)
WITH a, d, count(t) AS uses, min(t.timestamp) AS first_seen, max(t.timestamp) AS last_seen
MERGE (a)-[u:USED_DEVICE]->(d)
SET u.count = uses, u.first_seen = first_seen, u.last_seen = last_seen
"""


_DELETE_TRANSACTIONS = """
UNWIND $ids AS id
MATCH (t:Transaction {transaction_id: id})
OPTIONAL MATCH (a:Account)-[:SENT]->(t)
WITH t, collect(DISTINCT a.account_id) AS senders
DETACH DELETE t
WITH senders
UNWIND senders AS acc
RETURN collect(DISTINCT acc) AS accounts
"""

# Accounts, devices and beneficiaries no longer linked to any transaction.
_DELETE_ORPHANS = """
MATCH (n)
WHERE (n:Account OR n:Device OR n:Beneficiary) AND NOT (n)--()
DELETE n
RETURN count(n) AS removed
"""


@dataclass
class SyncReport:
    transactions: int
    nodes: dict[str, int]
    relationships: dict[str, int]

    def summary(self) -> str:
        nodes = ", ".join(f"{label}: {n}" for label, n in self.nodes.items())
        rels = ", ".join(f"{rel}: {n}" for rel, n in self.relationships.items())
        return f"{self.transactions} transactions projected\n       Nodes -> {nodes}\n       Relationships -> {rels}"


def _row(doc: dict) -> dict:
    return {
        "transaction_id": doc["transaction_id"],
        "sender_account": doc["sender_account"],
        "receiver_account": doc.get("receiver_account"),
        "beneficiary_id": doc.get("beneficiary_id"),
        "device_id": doc["device_id"],
        "device_kind": DEVICE_KINDS.get(doc.get("channel"), "personal"),
        "props": {k: doc[k] for k in TRANSACTION_PROPERTIES if doc.get(k) is not None},
    }


def project_transactions(driver: Driver, docs: list[dict], database: str = "neo4j") -> int:
    """Create or update the graph projection of the given MongoDB documents."""
    if not docs:
        return 0
    rows = [_row(d) for d in docs]
    with driver.session(database=database) as session:
        def work(tx):
            record = tx.run(_DETACH_OLD, ids=[r["transaction_id"] for r in rows]).single()
            accounts = set(record["accounts"] if record else [])
            tx.run(_UPSERT, rows=rows).consume()
            accounts |= {r["sender_account"] for r in rows}
            tx.run(_REFRESH_USED_DEVICE, accounts=sorted(accounts)).consume()
            tx.run(_DELETE_ORPHANS).consume()
        session.execute_write(work)
    return len(rows)


def delete_transactions(driver: Driver, transaction_ids: list[str], database: str = "neo4j") -> None:
    """Remove transactions from the graph, then the relationships and nodes that became orphans."""
    if not transaction_ids:
        return
    with driver.session(database=database) as session:
        def work(tx):
            record = tx.run(_DELETE_TRANSACTIONS, ids=list(transaction_ids)).single()
            accounts = record["accounts"] if record else []
            tx.run(_REFRESH_USED_DEVICE, accounts=accounts).consume()
            tx.run(_DELETE_ORPHANS).consume()
        session.execute_write(work)


def project_all(db: Database, driver: Driver, database: str = "neo4j", batch_size: int = 250) -> int:
    """Project every transaction stored in MongoDB, in batches."""
    total, batch = 0, []
    for doc in db[TRANSACTIONS].find({}, {"_id": 0}).sort("transaction_id", 1):
        batch.append(doc)
        if len(batch) >= batch_size:
            total += project_transactions(driver, batch, database)
            batch = []
    total += project_transactions(driver, batch, database)
    return total


def reset_graph(driver: Driver, database: str = "neo4j") -> None:
    """Delete every node of the model (used for a full rebuild)."""
    labels = list(NODE_KEYS)
    with driver.session(database=database) as session:
        session.run(
            "MATCH (n) WHERE any(l IN labels(n) WHERE l IN $labels) "
            "CALL (n) { DETACH DELETE n } IN TRANSACTIONS OF 1000 ROWS",
            labels=labels,
        ).consume()


def graph_counts(driver: Driver, database: str = "neo4j") -> tuple[dict[str, int], dict[str, int]]:
    nodes, rels = {}, {}
    with driver.session(database=database) as session:
        for label in NODE_KEYS:
            nodes[label] = session.run(f"MATCH (n:{label}) RETURN count(n) AS c").single()["c"]
        for rel in ("SENT", "RECEIVED_BY", "TO_BENEFICIARY", "VIA_DEVICE", "USED_DEVICE"):
            rels[rel] = session.run(f"MATCH ()-[r:{rel}]->() RETURN count(r) AS c").single()["c"]
    return nodes, rels


def sync_all(db: Database, driver: Driver, database: str = "neo4j", reset: bool = False) -> SyncReport:
    apply_schema(driver, database)
    if reset:
        reset_graph(driver, database)
    count = project_all(db, driver, database)
    nodes, rels = graph_counts(driver, database)
    return SyncReport(count, nodes, rels)
