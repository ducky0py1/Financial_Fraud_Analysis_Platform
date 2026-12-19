from collections import defaultdict
from datetime import datetime, timedelta

from data.generator import generate
from mongo.schema import validate_transaction

TRANSACTIONS, SCENARIOS = generate(500, seed=42)


def test_generates_500_valid_transactions_with_unique_ids():
    assert len(TRANSACTIONS) == 500
    assert all(validate_transaction(t) == [] for t in TRANSACTIONS)
    assert len({t["transaction_id"] for t in TRANSACTIONS}) == 500


def test_is_reproducible_with_the_same_seed():
    assert generate(500, seed=42) == (TRANSACTIONS, SCENARIOS)
    assert generate(500, seed=7)[0] != TRANSACTIONS


def test_every_rule_has_injected_scenarios():
    rules = {s["rule"] for s in SCENARIOS}
    assert {"R1", "R2", "R3"} <= rules


def test_shared_devices_only_come_from_injected_scenarios():
    accounts_per_device = defaultdict(set)
    for t in TRANSACTIONS:
        if t["channel"] in ("web", "mobile"):  # ATMs and branches are shared by nature
            accounts_per_device[t["device_id"]].add(t["sender_account"])
    shared = {d for d, accs in accounts_per_device.items() if len(accs) >= 3}
    expected = {s["device_id"] for s in SCENARIOS if s["rule"] in ("R1", "R1+R3")}
    assert shared == expected


def test_injected_chains_are_successive_and_within_24_hours():
    by_id = {t["transaction_id"]: t for t in TRANSACTIONS}
    for scenario in (s for s in SCENARIOS if "R3" in s["rule"]):
        chain = [by_id[i] for i in scenario["transaction_ids"]]
        for a, b in zip(chain, chain[1:]):
            assert a["receiver_account"] == b["sender_account"]
            assert a["timestamp"] < b["timestamp"]
        span = datetime.fromisoformat(chain[-1]["timestamp"]) - datetime.fromisoformat(chain[0]["timestamp"])
        assert span < timedelta(hours=24)
