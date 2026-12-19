"""Neo4j graph model: labels, relationship types and constraints.

See docs/graph_model.md for the reasoning behind each element.
"""

from __future__ import annotations

from neo4j import Driver

# Node label -> unique business identifier property
NODE_KEYS = {
    "Account": "account_id",
    "Device": "device_id",
    "Beneficiary": "beneficiary_id",
    "Transaction": "transaction_id",
}

# (start label, relationship type, end label)
RELATIONSHIPS = [
    ("Account", "SENT", "Transaction"),           # who initiated the operation
    ("Transaction", "RECEIVED_BY", "Account"),    # receiving account (transfers only)
    ("Transaction", "TO_BENEFICIARY", "Beneficiary"),
    ("Transaction", "VIA_DEVICE", "Device"),
    ("Account", "USED_DEVICE", "Device"),         # shortcut for rule R1 (shared device)
]

CONSTRAINTS = [
    f"CREATE CONSTRAINT {label.lower()}_{key} IF NOT EXISTS "
    f"FOR (n:{label}) REQUIRE n.{key} IS UNIQUE"
    for label, key in NODE_KEYS.items()
]

INDEXES = [
    "CREATE INDEX transaction_timestamp IF NOT EXISTS FOR (t:Transaction) ON (t.timestamp)",
]


def apply_schema(driver: Driver, database: str = "neo4j") -> None:
    """Create the uniqueness constraints and indexes. Safe to run twice."""
    with driver.session(database=database) as session:
        for statement in CONSTRAINTS + INDEXES:
            session.run(statement).consume()
