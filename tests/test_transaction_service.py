"""CRUD + synchronisation tests.

The Neo4j part is replaced by a fake driver that records calls, or by a driver
that fails, to check that MongoDB stays the source of truth and that errors
are reported. The real end-to-end check is in tests/test_graph_sync.py.
"""

import json
from pathlib import Path

import mongomock
import pytest

import mongo.transactions as service_module
from mongo.schema import TRANSACTIONS
from mongo.transactions import TransactionService, ValidationError

SAMPLES = json.loads((Path(__file__).parent.parent / "docs" / "sample_transaction.json").read_text(encoding="utf-8"))


@pytest.fixture
def calls(monkeypatch):
    recorded = []
    monkeypatch.setattr(service_module, "project_transactions",
                        lambda driver, docs, database: recorded.append(("project", [d["transaction_id"] for d in docs])))
    monkeypatch.setattr(service_module, "delete_transactions",
                        lambda driver, ids, database: recorded.append(("delete", list(ids))))
    return recorded


@pytest.fixture
def service():
    db = mongomock.MongoClient()["test"]
    db[TRANSACTIONS].create_index("transaction_id", unique=True)
    return TransactionService(db, driver=object())


def test_create_writes_mongodb_then_projects(service, calls):
    result = service.create(SAMPLES[0])
    assert result.graph_synced
    assert service.get("TRX001")["amount"] == 5000
    assert calls == [("project", ["TRX001"])]


def test_create_rejects_invalid_and_duplicate(service, calls):
    with pytest.raises(ValidationError):
        service.create(dict(SAMPLES[0], amount=-5))
    service.create(SAMPLES[0])
    with pytest.raises(ValidationError, match="already exists"):
        service.create(SAMPLES[0])
    assert calls == [("project", ["TRX001"])]


def test_update_changes_amount_and_device_and_reprojects(service, calls):
    service.create(SAMPLES[0])
    result = service.update("TRX001", {"amount": 7500, "device_id": "DEV777"})
    assert result.graph_synced
    stored = service.get("TRX001")
    assert stored["amount"] == 7500 and stored["device_id"] == "DEV777"
    assert calls[-1] == ("project", ["TRX001"])


def test_update_cannot_change_id_or_break_the_schema(service, calls):
    service.create(SAMPLES[0])
    with pytest.raises(ValidationError):
        service.update("TRX001", {"transaction_id": "TRX999"})
    with pytest.raises(ValidationError):
        service.update("TRX001", {"receiver_account": None})
    assert service.get("TRX001")["receiver_account"] == "ACC002"


def test_delete_removes_from_mongodb_and_graph(service, calls):
    service.create(SAMPLES[0])
    service.delete("TRX001")
    assert service.get("TRX001") is None
    assert calls[-1] == ("delete", ["TRX001"])
    with pytest.raises(KeyError):
        service.delete("TRX001")


def test_neo4j_failure_keeps_mongodb_change_and_reports_error(service, monkeypatch, caplog):
    def broken(*args, **kwargs):
        raise ConnectionError("Neo4j unavailable")
    monkeypatch.setattr(service_module, "project_transactions", broken)
    result = service.create(SAMPLES[0])
    assert not result.graph_synced
    assert "Neo4j unavailable" in result.message and "sync_graph.py" in result.message
    assert service.get("TRX001") is not None
    assert "synchronisation failed for TRX001" in caplog.text


def test_only_admin_can_modify(service):
    with pytest.raises(PermissionError):
        service.create(SAMPLES[0], role="analyst")
