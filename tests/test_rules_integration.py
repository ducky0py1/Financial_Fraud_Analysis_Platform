"""Positive and negative tests of R1, R2 and R3 on small hand-made datasets, and of the analysis engine.

Needs MongoDB and Neo4j (RUN_INTEGRATION=1). The Neo4j database of .env is emptied.
"""

import os
from datetime import datetime, timedelta

import pytest

pytestmark = pytest.mark.skipif(os.environ.get("RUN_INTEGRATION") != "1",
                                reason="needs MongoDB and Neo4j (RUN_INTEGRATION=1)")

T0 = datetime(2026, 11, 10, 9, 0)
_counter = iter(range(1, 10_000))


def tx(sender, hours, device="DEV001", receiver=None, beneficiary=None, kind="transfer", channel="mobile",
       status="completed", amount=1000.0):
    doc = {"transaction_id": f"TRX{next(_counter):04d}", "sender_account": sender, "device_id": device,
           "amount": amount, "currency": "MAD", "timestamp": T0 + timedelta(hours=hours),
           "transaction_type": kind, "status": status, "channel": channel}
    if kind == "transfer":
        doc["receiver_account"] = receiver or "ACC900"
        doc["beneficiary_id"] = beneficiary or "BEN" + doc["receiver_account"][3:]
    return doc


@pytest.fixture(scope="module")
def env():
    from config import load_settings
    from graph.client import get_driver
    from mongo.client import get_database

    settings = load_settings()
    driver = get_driver(settings)
    yield get_database(settings), driver, settings.neo4j_database
    driver.close()


def load(env, docs):
    from graph.sync import project_transactions, reset_graph

    _, driver, database = env
    reset_graph(driver, database)
    project_transactions(driver, docs, database)


# -- R1 ----------------------------------------------------------------------------------------------------------
def test_r1_positive_three_accounts_on_one_phone(env):
    from rules.r1_shared_device import detect

    load(env, [tx("ACC001", 0, "DEV050"), tx("ACC002", 30, "DEV050"), tx("ACC003", 200, "DEV050")])
    found = detect(env[1], database=env[2])
    assert len(found) == 1
    assert found[0].devices == ["DEV050"] and sorted(found[0].accounts) == ["ACC001", "ACC002", "ACC003"]
    assert "DEV050" in found[0].description


def test_r1_negative_single_account_or_atm_or_spread_over_time(env):
    from rules.r1_shared_device import detect

    load(env, [
        tx("ACC001", 0, "DEV050"), tx("ACC001", 5, "DEV050"), tx("ACC001", 9, "DEV050"),          # one account only
        *[tx(f"ACC01{i}", i, "DEV901", kind="withdrawal", channel="atm") for i in range(5)],     # shared ATM
        tx("ACC021", 0, "DEV060"), tx("ACC022", 24 * 20, "DEV060"), tx("ACC023", 24 * 40, "DEV060"),  # > 30 days
    ])
    assert detect(env[1], database=env[2]) == []


# -- R2 ----------------------------------------------------------------------------------------------------------
def test_r2_positive_three_senders_same_beneficiary_in_a_day(env):
    from rules.r2_common_beneficiary import detect

    load(env, [tx("ACC001", 0, "DEV001", "ACC500"), tx("ACC002", 3, "DEV002", "ACC500"),
               tx("ACC003", 20, "DEV003", "ACC500")])
    found = detect(env[1], database=env[2])
    assert len(found) == 1 and found[0].beneficiaries == ["BEN500"]
    assert len(found[0].transactions) == 3 and len(found[0].accounts) == 3


def test_r2_negative_spread_out_or_failed_or_merchant_payments(env):
    from rules.r2_common_beneficiary import detect

    load(env, [
        tx("ACC001", 0, "DEV001", "ACC500"), tx("ACC002", 30, "DEV002", "ACC500"),
        tx("ACC003", 60, "DEV003", "ACC500"),                                                      # > 24 h apart
        tx("ACC004", 0, "DEV004", "ACC600"), tx("ACC005", 1, "DEV005", "ACC600"),
        tx("ACC006", 2, "DEV006", "ACC600", status="failed"),                                      # one failed
        *[tx(f"ACC02{i}", i, f"DEV02{i}", kind="payment", beneficiary="BEN501") for i in range(5)],  # shop
    ])
    assert detect(env[1], database=env[2]) == []


# -- R3 ----------------------------------------------------------------------------------------------------------
def test_r3_positive_full_path_identified(env):
    from rules.r3_transfer_chain import detect

    docs = [tx("ACC001", 0, receiver="ACC002"), tx("ACC002", 2, receiver="ACC003"),
            tx("ACC003", 4, receiver="ACC004"), tx("ACC004", 6, receiver="ACC005")]
    load(env, docs)
    found = detect(env[1], database=env[2])
    assert len(found) == 1  # one maximal chain, not its sub-chains
    assert found[0].details["path"] == ["ACC001", "ACC002", "ACC003", "ACC004", "ACC005"]
    assert found[0].transactions == [d["transaction_id"] for d in docs]


def test_r3_negative_too_slow_or_wrong_order(env):
    from rules.r3_transfer_chain import detect

    load(env, [
        tx("ACC001", 0, receiver="ACC002"), tx("ACC002", 15, receiver="ACC003"),
        tx("ACC003", 30, receiver="ACC004"),                       # 30 h from first to last transfer
        tx("ACC011", 5, receiver="ACC012"), tx("ACC012", 3, receiver="ACC013"),
        tx("ACC013", 4, receiver="ACC014"),                        # second transfer happens before the first
    ])
    assert detect(env[1], database=env[2]) == []


# -- Engine --------------------------------------------------------------------------------------------------------
def test_analysis_on_generated_data_finds_exactly_the_injected_scenarios_and_does_not_duplicate(env):
    from data.generator import generate
    from graph.sync import sync_all
    from mongo.collections import ALERTS, ANALYSIS_RUNS, COUNTERS, ensure_all_collections
    from mongo.importer import import_transactions
    from mongo.schema import TRANSACTIONS
    from rules.engine import run_analysis

    db, driver, database = env
    for name in (TRANSACTIONS, ALERTS, ANALYSIS_RUNS, COUNTERS):
        db[name].delete_many({})
    ensure_all_collections(db)
    transactions, scenarios = generate(500, seed=42)
    import_transactions(db, transactions)
    sync_all(db, driver, database, reset=True)

    first = run_analysis(db, driver, database=database)
    assert first.status == "completed"
    assert first.alerts_per_rule == {"R1": 4, "R2": 3, "R3": 4}
    planted = {s["device_id"] for s in scenarios if "device_id" in s}
    assert {a["entities"]["devices"][0] for a in db[ALERTS].find({"rule": "R1"})} == planted

    second = run_analysis(db, driver, database=database)
    assert second.new_alerts == 0 and second.repeated_alerts == 11
    assert db[ALERTS].count_documents({}) == 11
    assert db[ALERTS].find_one({"rule": "R3"})["times_detected"] == 2
    runs = list(db[ANALYSIS_RUNS].find().sort("run_id", 1))
    assert [r["status"] for r in runs] == ["completed", "completed"]
    assert runs[0]["alerts_per_rule"] == {"R1": 4, "R2": 3, "R3": 4} and runs[0]["transactions_examined"] == 500


def test_changing_a_threshold_changes_the_result_without_code(env):
    """SCRUM-39: 3 accounts on one phone is an alert with the default threshold, not with R1_MIN_ACCOUNTS=4."""
    from rules import r1_shared_device
    from rules.base import RuleSettings

    _, driver, database = env
    load(env, [tx("ACC001", 0, "DEV050"), tx("ACC002", 24, "DEV050"), tx("ACC003", 48, "DEV050")])
    assert len(r1_shared_device.detect(driver, RuleSettings.from_env({}), database)) == 1
    assert r1_shared_device.detect(driver, RuleSettings.from_env({"R1_MIN_ACCOUNTS": "4"}), database) == []
