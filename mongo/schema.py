"""Schema of the ``transactions`` collection.

The same definition is used in two places:

* ``validate_transaction`` checks a document in Python before it is inserted,
  and returns readable error messages (shown to the administrator);
* ``TRANSACTION_JSON_SCHEMA`` is installed as a MongoDB ``$jsonSchema``
  validator, so the database itself also rejects malformed documents.

See docs/transaction_schema.md for the full description.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from pymongo import ASCENDING, DESCENDING, IndexModel
from pymongo.database import Database

TRANSACTIONS = "transactions"

TRANSACTION_TYPES = ("transfer", "payment", "withdrawal", "deposit")
STATUSES = ("completed", "pending", "failed")
CHANNELS = ("web", "mobile", "atm", "branch")
CURRENCIES = ("MAD", "EUR", "USD")

MAX_AMOUNT = 1_000_000

ID_PATTERNS = {
    "transaction_id": r"^TRX\d{3,}$",
    "sender_account": r"^ACC\d{3,}$",
    "receiver_account": r"^ACC\d{3,}$",
    "beneficiary_id": r"^BEN\d{3,}$",
    "device_id": r"^DEV\d{3,}$",
}

REQUIRED_FIELDS = (
    "transaction_id",
    "sender_account",
    "device_id",
    "amount",
    "currency",
    "timestamp",
    "transaction_type",
    "status",
    "channel",
)
OPTIONAL_FIELDS = ("receiver_account", "beneficiary_id", "location")
ALL_FIELDS = REQUIRED_FIELDS + OPTIONAL_FIELDS

# Which counterpart each transaction type needs.
#   transfer  : account -> account (receiver_account + beneficiary_id)
#   payment   : account -> merchant (beneficiary_id only)
#   withdrawal: cash out of sender_account (no counterpart)
#   deposit   : cash into sender_account (no counterpart)
COUNTERPART_RULES = {
    "transfer": {"receiver_account": True, "beneficiary_id": True},
    "payment": {"receiver_account": False, "beneficiary_id": True},
    "withdrawal": {"receiver_account": False, "beneficiary_id": False},
    "deposit": {"receiver_account": False, "beneficiary_id": False},
}


def parse_timestamp(value: Any) -> datetime | None:
    """Accept a datetime or an ISO 8601 string; return None if invalid."""
    if isinstance(value, datetime):
        return value
    if isinstance(value, str):
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    return None


def validate_transaction(doc: dict) -> list[str]:
    """Return a list of human-readable errors (empty list = valid document)."""
    errors: list[str] = []
    if not isinstance(doc, dict):
        return ["Transaction must be a JSON object."]

    for field in REQUIRED_FIELDS:
        if doc.get(field) in (None, ""):
            errors.append(f"Missing required field '{field}'.")

    unknown = sorted(set(doc) - set(ALL_FIELDS) - {"_id"})
    if unknown:
        errors.append("Unknown field(s): " + ", ".join(unknown) + ".")

    for field, pattern in ID_PATTERNS.items():
        value = doc.get(field)
        if value in (None, ""):
            continue
        if not isinstance(value, str) or not re.match(pattern, value):
            errors.append(f"Field '{field}' has an invalid format: {value!r}.")

    amount = doc.get("amount")
    if amount is not None:
        if isinstance(amount, bool) or not isinstance(amount, (int, float)):
            errors.append("Field 'amount' must be a number.")
        elif not 0 < amount <= MAX_AMOUNT:
            errors.append(f"Field 'amount' must be greater than 0 and at most {MAX_AMOUNT}.")

    for field, allowed in (
        ("currency", CURRENCIES),
        ("transaction_type", TRANSACTION_TYPES),
        ("status", STATUSES),
        ("channel", CHANNELS),
    ):
        value = doc.get(field)
        if value not in (None, "") and value not in allowed:
            errors.append(f"Field '{field}' must be one of {', '.join(allowed)} (got {value!r}).")

    if doc.get("timestamp") not in (None, "") and parse_timestamp(doc.get("timestamp")) is None:
        errors.append("Field 'timestamp' must be an ISO 8601 date-time.")

    location = doc.get("location")
    if location is not None and not isinstance(location, str):
        errors.append("Field 'location' must be a string.")

    rules = COUNTERPART_RULES.get(doc.get("transaction_type"))
    if rules:
        for field, needed in rules.items():
            present = doc.get(field) not in (None, "")
            if needed and not present:
                errors.append(f"Field '{field}' is required for a {doc['transaction_type']}.")
            if not needed and present:
                errors.append(f"Field '{field}' must be empty for a {doc['transaction_type']}.")

    sender, receiver = doc.get("sender_account"), doc.get("receiver_account")
    if sender and receiver and sender == receiver:
        errors.append("Sender and receiver accounts must be different.")

    return errors


def normalize_transaction(doc: dict) -> dict:
    """Return a copy ready for MongoDB: timestamp as a real date, empty optionals removed."""
    clean = {k: v for k, v in doc.items() if k in ALL_FIELDS and v not in (None, "")}
    clean["timestamp"] = parse_timestamp(clean["timestamp"])
    clean["amount"] = float(clean["amount"])
    return clean


TRANSACTION_JSON_SCHEMA = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": list(REQUIRED_FIELDS),
        "properties": {
            "transaction_id": {"bsonType": "string", "pattern": ID_PATTERNS["transaction_id"]},
            "sender_account": {"bsonType": "string", "pattern": ID_PATTERNS["sender_account"]},
            "receiver_account": {"bsonType": "string", "pattern": ID_PATTERNS["receiver_account"]},
            "beneficiary_id": {"bsonType": "string", "pattern": ID_PATTERNS["beneficiary_id"]},
            "device_id": {"bsonType": "string", "pattern": ID_PATTERNS["device_id"]},
            "amount": {"bsonType": ["double", "int", "long", "decimal"], "minimum": 0, "exclusiveMinimum": True,
                       "maximum": MAX_AMOUNT},
            "currency": {"enum": list(CURRENCIES)},
            "timestamp": {"bsonType": "date"},
            "transaction_type": {"enum": list(TRANSACTION_TYPES)},
            "status": {"enum": list(STATUSES)},
            "channel": {"enum": list(CHANNELS)},
            "location": {"bsonType": "string"},
        },
    }
}

TRANSACTION_INDEXES = [
    IndexModel([("transaction_id", ASCENDING)], unique=True, name="uniq_transaction_id"),
    IndexModel([("sender_account", ASCENDING), ("timestamp", DESCENDING)], name="sender_time"),
    IndexModel([("device_id", ASCENDING), ("timestamp", DESCENDING)], name="device_time"),
    IndexModel([("beneficiary_id", ASCENDING), ("timestamp", DESCENDING)], name="beneficiary_time"),
    IndexModel([("timestamp", DESCENDING)], name="time"),
]


def ensure_transactions_collection(db: Database) -> None:
    """Create (or update) the collection with its validator and indexes. Safe to run twice."""
    if TRANSACTIONS in db.list_collection_names():
        db.command("collMod", TRANSACTIONS, validator=TRANSACTION_JSON_SCHEMA, validationLevel="strict")
    else:
        db.create_collection(TRANSACTIONS, validator=TRANSACTION_JSON_SCHEMA, validationLevel="strict")
    db[TRANSACTIONS].create_indexes(TRANSACTION_INDEXES)
