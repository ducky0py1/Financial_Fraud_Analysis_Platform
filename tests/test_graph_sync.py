"""Graph projection tests.

The integration test needs running MongoDB and Neo4j databases (settings from .env)
and is skipped unless RUN_INTEGRATION=1. It empties the configured Neo4j database
and MongoDB test collection, so point .env to test databases before running it:

    set RUN_INTEGRATION=1   (PowerShell: $env:RUN_INTEGRATION=1)
    pytest tests/test_graph_sync.py
"""

import json
import os
from pathlib import Path

import pytest

from graph.sync import _row

SAMPLES = json.loads((Path(__file__).parent.parent / "docs" / "sample_transaction.json").read_text(encoding="utf-8"))


def test_row_maps_mongodb_fields_to_graph_parameters():
    row = _row(SAMPLES[0])
    assert row["sender_account"] == "ACC001" and row["receiver_account"] == "ACC002"
    assert row["device_kind"] == "personal"
    assert "transaction_id" not in row["props"] and row["props"]["amount"] == 5000


def test_row_without_counterpart_and_atm_device():
    row = _row(SAMPLES[2])
    assert row["receiver_account"] is None and row["beneficiary_id"] is None
    assert row["device_kind"] == "atm"


@pytest.mark.skipif(os.environ.get("RUN_INTEGRATION") != "1", reason="needs MongoDB and Neo4j (RUN_INTEGRATION=1)")
def test_projection_matches_mongodb_and_finds_injected_scenarios():
    from config import load_settings
    from data.generator import generate
    from graph.client import get_driver
    from graph.sync import project_transactions, sync_all
    from mongo.client import get_database
    from mongo.importer import import_transactions
    from mongo.schema import TRANSACTIONS

    settings = load_settings()
    db = get_database(settings)
    db[TRANSACTIONS].delete_many({})
    transactions, scenarios = generate(500, seed=42)
    import_transactions(db, transactions)

    with get_driver(settings) as driver:
        report = sync_all(db, driver, settings.neo4j_database, reset=True)
        assert report.nodes["Transaction"] == 500
        assert report.relationships["SENT"] == 500

        # Running the projection again creates nothing new.
        again = sync_all(db, driver, settings.neo4j_database)
        assert again.nodes == report.nodes and again.relationships == report.relationships

        records, _, _ = driver.execute_query(
            "MATCH (a:Account)-[:USED_DEVICE]->(d:Device {kind: 'personal'}) "
            "WITH d, count(DISTINCT a) AS n WHERE n >= 3 RETURN collect(d.device_id) AS devices",
            database_=settings.neo4j_database,
        )
        expected = {s["device_id"] for s in scenarios if s["rule"] in ("R1", "R1+R3")}
        assert set(records[0]["devices"]) == expected

        # An updated transaction is re-projected in place.
        doc = db[TRANSACTIONS].find_one({"transaction_id": "TRX0001"}, {"_id": 0})
        moved = dict(doc, sender_account="ACC002")
        project_transactions(driver, [moved], settings.neo4j_database)
        records, _, _ = driver.execute_query(
            "MATCH (a:Account)-[:SENT]->(:Transaction {transaction_id: 'TRX0001'}) RETURN collect(a.account_id) AS s",
            database_=settings.neo4j_database,
        )
        assert records[0]["s"] == ["ACC002"]
        project_transactions(driver, [doc], settings.neo4j_database)


@pytest.mark.skipif(os.environ.get("RUN_INTEGRATION") != "1", reason="needs MongoDB and Neo4j (RUN_INTEGRATION=1)")
def test_crud_keeps_mongodb_and_neo4j_identical():
    from config import load_settings
    from graph.client import get_driver
    from graph.sync import graph_counts, sync_all
    from mongo.client import get_database
    from mongo.schema import TRANSACTIONS
    from mongo.transactions import TransactionService

    settings = load_settings()
    db = get_database(settings)
    with get_driver(settings) as driver:
        sync_all(db, driver, settings.neo4j_database, reset=True)
        service = TransactionService(db, driver, settings.neo4j_database)
        before_nodes, _ = graph_counts(driver, settings.neo4j_database)

        new = dict(SAMPLES[0], transaction_id="TRX9001", sender_account="ACC901",
                   receiver_account="ACC902", beneficiary_id="BEN902", device_id="DEV801")
        assert service.create(new).graph_synced
        assert service.update("TRX9001", {"amount": 1234.5, "device_id": "DEV802"}).graph_synced
        records, _, _ = driver.execute_query(
            "MATCH (:Transaction {transaction_id: 'TRX9001'})-[:VIA_DEVICE]->(d) RETURN d.device_id AS d, "
            "EXISTS { MATCH (:Device {device_id: 'DEV801'}) } AS old_device_left",
            database_=settings.neo4j_database)
        assert records[0]["d"] == "DEV802" and records[0]["old_device_left"] is False

        assert service.delete("TRX9001").graph_synced
        nodes, _ = graph_counts(driver, settings.neo4j_database)
        assert nodes == before_nodes  # the new accounts, device and beneficiary were orphans and are gone
        assert nodes["Transaction"] == db[TRANSACTIONS].count_documents({})
