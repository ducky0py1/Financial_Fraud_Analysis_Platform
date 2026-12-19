"""Dashboard data functions on the generated dataset (500 transactions, 11 alerts).

Needs MongoDB and Neo4j (RUN_INTEGRATION=1). Both databases of .env are emptied and reloaded.
"""

import os
from datetime import datetime

import pytest

pytestmark = pytest.mark.skipif(os.environ.get("RUN_INTEGRATION") != "1",
                                reason="needs MongoDB and Neo4j (RUN_INTEGRATION=1)")


@pytest.fixture(scope="module")
def env():
    from pathlib import Path

    from config import load_settings
    from graph.client import get_driver
    from graph.sync import sync_all
    from mongo.client import get_database
    from mongo.collections import ALERTS, ANALYSIS_RUNS, COUNTERS, ensure_all_collections
    from mongo.importer import ADMIN_ROLE, import_transactions, read_file
    from mongo.schema import TRANSACTIONS
    from rules.engine import run_analysis

    settings = load_settings()
    db, driver = get_database(settings), get_driver(settings)
    for name in (TRANSACTIONS, ALERTS, ANALYSIS_RUNS, COUNTERS):
        db[name].delete_many({})
    ensure_all_collections(db)
    rows = read_file(Path(__file__).resolve().parent.parent / "data" / "generated" / "transactions.json")
    import_transactions(db, rows, ADMIN_ROLE)
    sync_all(db, driver, settings.neo4j_database, reset=True)
    run_analysis(db, driver, database=settings.neo4j_database, triggered_by="test")
    yield db, driver, settings.neo4j_database
    driver.close()


def test_overview(env):
    from app import queries

    db, _, _ = env
    o = queries.overview(db)
    assert o["transactions"] == 500 and o["alerts"] == 11
    assert o["by_rule"] == {"R1": 4, "R2": 3, "R3": 4}
    assert o["by_priority"] == {"high": 4, "medium": 5, "low": 2}
    assert 0 < o["accounts_flagged"] < o["accounts_total"]
    assert 0 < o["amount_under_alert"] < o["volume"]


def test_alert_filters_combine(env):
    from app import queries

    db, _, _ = env
    assert len(queries.list_alerts(db)) == 11
    assert {a["rule"] for a in queries.list_alerts(db, rules=["R3"])} == {"R3"}
    high_r3 = queries.list_alerts(db, rules=["R3"], priorities=["high"])
    assert high_r3 and all(a["rule"] == "R3" and a["priority"] == "high" for a in high_r3)
    assert queries.list_alerts(db, start=datetime(2027, 1, 1)) == []
    first_half = queries.list_alerts(db, end=datetime(2026, 11, 15))
    assert 0 < len(first_half) < 11
    ordered = [a["priority"] for a in queries.list_alerts(db)]
    assert ordered == sorted(ordered, key=queries.PRIORITY_ORDER.get)


def test_network_and_alert_subgraph(env):
    from app import queries

    db, driver, database = env
    full = queries.network(driver, database)
    kinds = {n["kind"] for n in full["nodes"]}
    assert {"account", "device", "merchant"} <= kinds
    alert = queries.list_alerts(db, rules=["R3"], priorities=["high"])[0]
    ids = alert["entities"]["transactions"]
    sub = queries.network(driver, database, ids)
    assert {t for e in sub["edges"] for t in e["transactions"]} == set(ids)
    assert set(alert["entities"]["accounts"]) <= {n["id"] for n in sub["nodes"]}
    assert queries.graph_transaction_count(driver, database) == 500


def test_report_follows_the_filters(env):
    from app import queries
    from reports.pdf_report import build_pdf

    db, _, _ = env
    ctx = queries.report_context(db, "tester", rules=["R3"])
    assert len(ctx.alerts) == 4 and {a["rule"] for a in ctx.alerts} == {"R3"}
    assert set(ctx.transactions) == {t for a in ctx.alerts for t in a["entities"]["transactions"]}
    assert build_pdf(ctx).startswith(b"%PDF")
