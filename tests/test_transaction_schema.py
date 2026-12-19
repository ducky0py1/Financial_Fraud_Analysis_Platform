import json
from datetime import datetime
from pathlib import Path

import pytest

from mongo.schema import normalize_transaction, validate_transaction

SAMPLES = json.loads((Path(__file__).parent.parent / "docs" / "sample_transaction.json").read_text())


def transfer(**overrides):
    doc = dict(SAMPLES[0])
    doc.update(overrides)
    return doc


@pytest.mark.parametrize("doc", SAMPLES, ids=lambda d: d["transaction_type"])
def test_documented_samples_are_valid(doc):
    assert validate_transaction(doc) == []


@pytest.mark.parametrize(
    "overrides, expected",
    [
        ({"transaction_id": None}, "Missing required field 'transaction_id'"),
        ({"device_id": "PHONE-1"}, "'device_id' has an invalid format"),
        ({"amount": 0}, "'amount' must be greater than 0"),
        ({"amount": "5000"}, "'amount' must be a number"),
        ({"currency": "GBP"}, "'currency' must be one of"),
        ({"status": "done"}, "'status' must be one of"),
        ({"timestamp": "18/11/2026"}, "'timestamp' must be an ISO 8601"),
        ({"receiver_account": "ACC001"}, "must be different"),
        ({"receiver_account": None}, "'receiver_account' is required for a transfer"),
        ({"is_fraud": True}, "Unknown field(s): is_fraud"),
    ],
)
def test_invalid_transfers_are_rejected(overrides, expected):
    errors = validate_transaction(transfer(**overrides))
    assert any(expected in e for e in errors), errors


def test_withdrawal_must_not_have_a_beneficiary():
    doc = dict(SAMPLES[2], beneficiary_id="BEN001")
    assert any("must be empty for a withdrawal" in e for e in validate_transaction(doc))


def test_normalize_converts_timestamp_and_drops_empty_fields():
    clean = normalize_transaction(dict(SAMPLES[1], receiver_account=None))
    assert isinstance(clean["timestamp"], datetime)
    assert "receiver_account" not in clean
    assert isinstance(clean["amount"], float)
