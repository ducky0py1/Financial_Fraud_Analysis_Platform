"""Check that the Neo4j graph matches MongoDB (SCRUM-34).

MongoDB is the source of truth. For every transaction the check compares the
graph projection with the document: the node must exist, carry the same
properties, and be linked to the same sender, receiver, beneficiary and device.
Graph transactions that no longer exist in MongoDB are reported too.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from neo4j import Driver
from pymongo.database import Database

from graph.sync import TRANSACTION_PROPERTIES
from mongo.schema import TRANSACTIONS

GRAPH_QUERY = """
MATCH (t:Transaction)
OPTIONAL MATCH (s:Account)-[:SENT]->(t)
OPTIONAL MATCH (t)-[:RECEIVED_BY]->(r:Account)
OPTIONAL MATCH (t)-[:TO_BENEFICIARY]->(b:Beneficiary)
OPTIONAL MATCH (t)-[:VIA_DEVICE]->(d:Device)
RETURN t AS t, s.account_id AS sender_account, r.account_id AS receiver_account,
       b.beneficiary_id AS beneficiary_id, d.device_id AS device_id
"""
LINKS = ("sender_account", "receiver_account", "beneficiary_id", "device_id")


@dataclass
class ConsistencyReport:
    mongo_count: int = 0
    graph_count: int = 0
    missing_in_graph: list[str] = field(default_factory=list)   # in MongoDB, not in Neo4j
    extra_in_graph: list[str] = field(default_factory=list)     # in Neo4j, deleted from MongoDB
    different: dict[str, list[str]] = field(default_factory=dict)  # id -> fields that differ

    @property
    def ok(self) -> bool:
        return not (self.missing_in_graph or self.extra_in_graph or self.different)

    def summary(self) -> str:
        if self.ok:
            return f"Consistent: {self.mongo_count} transactions in MongoDB and in Neo4j."
        return (f"{len(self.missing_in_graph)} missing in Neo4j, {len(self.extra_in_graph)} only in Neo4j, "
                f"{len(self.different)} different ({self.mongo_count} in MongoDB, {self.graph_count} in Neo4j).")


def _same(a, b) -> bool:
    if isinstance(a, float) or isinstance(b, float):
        return a is not None and b is not None and abs(float(a) - float(b)) < 0.005
    if hasattr(b, "to_native"):
        b = b.to_native()
    if isinstance(a, datetime) and isinstance(b, datetime):
        return a.replace(tzinfo=None, microsecond=0) == b.replace(tzinfo=None, microsecond=0)
    return a == b


def check(db: Database, driver: Driver, database: str = "neo4j") -> ConsistencyReport:
    docs = {d["transaction_id"]: d for d in db[TRANSACTIONS].find({}, {"_id": 0})}
    records, _, _ = driver.execute_query(GRAPH_QUERY, database_=database)
    graph = {}
    for r in records:
        node = dict(r["t"])
        graph[node["transaction_id"]] = {**node, **{k: r[k] for k in LINKS}}

    report = ConsistencyReport(mongo_count=len(docs), graph_count=len(graph))
    report.missing_in_graph = sorted(set(docs) - set(graph))
    report.extra_in_graph = sorted(set(graph) - set(docs))
    for tx_id in sorted(set(docs) & set(graph)):
        doc, node = docs[tx_id], graph[tx_id]
        wrong = [k for k in (*TRANSACTION_PROPERTIES, *LINKS) if k != "transaction_id"
                 and not _same(doc.get(k), node.get(k))]
        if wrong:
            report.different[tx_id] = wrong
    return report
