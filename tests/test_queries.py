"""Aggregation and Cypher query tests, run against the real databases (RUN_INTEGRATION=1).

They load the generated dataset (seed 42) into the databases configured in .env.
"""

import os

import pytest

pytestmark = pytest.mark.skipif(os.environ.get("RUN_INTEGRATION") != "1",
                                reason="needs MongoDB and Neo4j (RUN_INTEGRATION=1)")


@pytest.fixture(scope="module")
def dbs():
    from config import load_settings
    from data.generator import generate
    from graph.client import get_driver
    from graph.sync import sync_all
    from mongo.client import get_database
    from mongo.importer import import_transactions
    from mongo.schema import TRANSACTIONS

    settings = load_settings()
    db = get_database(settings)
    db[TRANSACTIONS].delete_many({})
    import_transactions(db, generate(500, seed=42)[0])
    driver = get_driver(settings)
    sync_all(db, driver, settings.neo4j_database, reset=True)
    yield db, driver, settings.neo4j_database
    driver.close()


def test_at_least_five_aggregations_return_results(dbs):
    from mongo import aggregations

    db, _, _ = dbs
    results = {name: aggregations.run(db, name) for name in aggregations.PIPELINES}
    assert len(results) >= 5 and all(results.values())
    assert len(results["transactions_per_day"]) == 30
    facet = results["breakdown"][0]
    assert sum(t["count"] for t in facet["by_type"]) == 500


def test_cypher_traversals(dbs):
    from graph import queries

    _, driver, database = dbs
    path = queries.run(driver, "money_path", database, from_account="ACC078", to_account="ACC106")
    assert path[0]["accounts"] == ["ACC078", "ACC104", "ACC105", "ACC106"]
    shared = queries.run(driver, "accounts_sharing_device", database, account_id="ACC116")
    assert shared[0]["device"] == "DEV119"
    assert queries.run(driver, "account_neighbours", database, account_id="ACC078")
    assert len(queries.run(driver, "device_network", database, device_id="DEV109")) == 5
