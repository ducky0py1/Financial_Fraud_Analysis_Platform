"""MongoDB <-> Neo4j consistency check (SCRUM-34). Needs both databases (RUN_INTEGRATION=1)."""

import os
from datetime import datetime

import pytest

pytestmark = pytest.mark.skipif(os.environ.get("RUN_INTEGRATION") != "1",
                                reason="needs MongoDB and Neo4j (RUN_INTEGRATION=1)")


def _tx(i, **extra):
    doc = {"transaction_id": f"TRX{i:04d}", "sender_account": "ACC001", "receiver_account": "ACC002",
           "beneficiary_id": "BEN002", "device_id": "DEV001", "amount": 100.0 + i, "currency": "MAD",
           "timestamp": datetime(2026, 11, 10, 9, i), "transaction_type": "transfer", "status": "completed",
           "channel": "mobile", "location": "Rabat"}
    doc.update(extra)
    return doc


@pytest.fixture
def env():
    from config import load_settings
    from graph.client import get_driver
    from graph.sync import reset_graph
    from mongo.client import get_database
    from mongo.collections import ensure_all_collections
    from mongo.transactions import TransactionService

    settings = load_settings()
    db, driver = get_database(settings), get_driver(settings)
    db["transactions"].delete_many({})
    ensure_all_collections(db)
    reset_graph(driver, settings.neo4j_database)
    service = TransactionService(db, driver, settings.neo4j_database)
    for i in range(1, 4):
        service.create(_tx(i))
    yield db, driver, settings.neo4j_database, service
    driver.close()


def test_crud_keeps_both_databases_consistent(env):
    from graph.consistency import check

    db, driver, database, service = env
    assert check(db, driver, database).ok
    service.update("TRX0002", {"amount": 999.0, "status": "failed", "receiver_account": "ACC009",
                               "beneficiary_id": "BEN009"})
    assert check(db, driver, database).ok
    service.update("TRX0003", {"transaction_type": "withdrawal", "receiver_account": None, "beneficiary_id": None})
    assert check(db, driver, database).ok
    service.delete("TRX0001")
    report = check(db, driver, database)
    assert report.ok and report.mongo_count == report.graph_count == 2


def test_differences_are_detected_and_repaired(env):
    from graph.consistency import check
    from graph.sync import sync_all

    db, driver, database, _ = env
    db["transactions"].update_one({"transaction_id": "TRX0001"}, {"$set": {"amount": 5.0}})   # changed behind the app
    db["transactions"].insert_one(_tx(9))                                                       # never projected
    driver.execute_query("MATCH (t:Transaction {transaction_id: 'TRX0003'}) DETACH DELETE t", database_=database)
    driver.execute_query("CREATE (:Transaction {transaction_id: 'TRX0777', amount: 1.0})", database_=database)

    report = check(db, driver, database)
    assert not report.ok
    assert report.missing_in_graph == ["TRX0003", "TRX0009"]
    assert report.extra_in_graph == ["TRX0777"]
    assert report.different == {"TRX0001": ["amount"]}

    sync_all(db, driver, database, reset=True)
    assert check(db, driver, database).ok
