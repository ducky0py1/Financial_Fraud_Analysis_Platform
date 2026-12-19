"""Create, update and delete transactions, keeping Neo4j in sync.

MongoDB is the source of truth: each operation is first written to MongoDB,
then immediately projected into Neo4j. If Neo4j fails, the MongoDB change is
kept, the error is logged (logs/app.log) and returned to the caller so the
interface can display it; `python scripts/sync_graph.py` repairs the graph.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from neo4j import Driver
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

from graph.sync import delete_transactions, project_transactions
from mongo.importer import ADMIN_ROLE
from mongo.schema import TRANSACTIONS, normalize_transaction, validate_transaction

log = logging.getLogger("fraud_platform.sync")


class ValidationError(ValueError):
    def __init__(self, errors: list[str]):
        super().__init__("; ".join(errors))
        self.errors = errors


@dataclass
class OperationResult:
    transaction_id: str
    graph_synced: bool
    graph_error: str | None = None

    @property
    def message(self) -> str:
        if self.graph_synced:
            return f"{self.transaction_id}: saved in MongoDB and Neo4j."
        return (f"{self.transaction_id}: saved in MongoDB, but Neo4j could not be updated ({self.graph_error}). "
                "Run scripts/sync_graph.py to repair the graph.")


class TransactionService:
    def __init__(self, db: Database, driver: Driver | None, neo4j_database: str = "neo4j"):
        self.collection = db[TRANSACTIONS]
        self.driver = driver
        self.neo4j_database = neo4j_database

    # -- helpers ---------------------------------------------------------------
    @staticmethod
    def _require_admin(role: str) -> None:
        if role != ADMIN_ROLE:
            raise PermissionError("Only an administrator can modify transactions.")

    def _sync(self, transaction_id: str, action) -> OperationResult:
        if self.driver is None:
            log.error("Neo4j not configured: %s not synchronised", transaction_id)
            return OperationResult(transaction_id, False, "Neo4j is not configured")
        try:
            action()
            log.info("Neo4j synchronised for %s", transaction_id)
            return OperationResult(transaction_id, True)
        except Exception as exc:  # noqa: BLE001 - any Neo4j failure must be reported, not crash the app
            log.error("Neo4j synchronisation failed for %s: %s", transaction_id, exc)
            return OperationResult(transaction_id, False, str(exc))

    # -- operations ------------------------------------------------------------
    def get(self, transaction_id: str) -> dict | None:
        return self.collection.find_one({"transaction_id": transaction_id}, {"_id": 0})

    def create(self, data: dict, role: str = ADMIN_ROLE) -> OperationResult:
        self._require_admin(role)
        errors = validate_transaction(data)
        if errors:
            raise ValidationError(errors)
        doc = normalize_transaction(data)
        try:
            self.collection.insert_one(dict(doc))
        except DuplicateKeyError:
            raise ValidationError([f"Transaction {doc['transaction_id']} already exists."]) from None
        log.info("Transaction %s created in MongoDB", doc["transaction_id"])
        return self._sync(doc["transaction_id"],
                          lambda: project_transactions(self.driver, [doc], self.neo4j_database))

    def update(self, transaction_id: str, changes: dict, role: str = ADMIN_ROLE) -> OperationResult:
        self._require_admin(role)
        current = self.get(transaction_id)
        if current is None:
            raise KeyError(f"Transaction {transaction_id} not found.")
        if changes.get("transaction_id", transaction_id) != transaction_id:
            raise ValidationError(["The transaction id cannot be changed."])
        merged = {**current, **changes}
        errors = validate_transaction(merged)
        if errors:
            raise ValidationError(errors)
        doc = normalize_transaction(merged)
        self.collection.replace_one({"transaction_id": transaction_id}, dict(doc))
        log.info("Transaction %s updated in MongoDB", transaction_id)
        return self._sync(transaction_id, lambda: project_transactions(self.driver, [doc], self.neo4j_database))

    def delete(self, transaction_id: str, role: str = ADMIN_ROLE) -> OperationResult:
        self._require_admin(role)
        result = self.collection.delete_one({"transaction_id": transaction_id})
        if result.deleted_count == 0:
            raise KeyError(f"Transaction {transaction_id} not found.")
        log.info("Transaction %s deleted from MongoDB", transaction_id)
        return self._sync(transaction_id,
                          lambda: delete_transactions(self.driver, [transaction_id], self.neo4j_database))
