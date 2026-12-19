"""Structure of the other MongoDB collections: alerts, analysis_runs and users.

See docs/transaction_schema.md (section "Other collections").
"""

from __future__ import annotations

from pymongo import ASCENDING, DESCENDING, IndexModel
from pymongo.database import Database

from mongo.schema import ensure_transactions_collection

ALERTS = "alerts"
ANALYSIS_RUNS = "analysis_runs"
USERS = "users"
COUNTERS = "counters"

RULES = ("R1", "R2", "R3")
PRIORITIES = ("high", "medium", "low")
RUN_STATUSES = ("running", "completed", "failed")
ROLES = ("admin", "analyst")

_string_list = {"bsonType": "array", "items": {"bsonType": "string"}}

ALERT_SCHEMA = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": ["alert_id", "run_id", "rule", "priority", "description", "entities", "signature", "created_at"],
        "properties": {
            "alert_id": {"bsonType": "string", "pattern": r"^ALT\d{3,}$"},
            "run_id": {"bsonType": "string", "pattern": r"^RUN\d{3,}$"},
            "rule": {"enum": list(RULES)},
            "priority": {"enum": list(PRIORITIES)},
            "description": {"bsonType": "string"},
            "entities": {
                "bsonType": "object",
                "properties": {
                    "accounts": _string_list,
                    "devices": _string_list,
                    "beneficiaries": _string_list,
                    "transactions": _string_list,
                },
            },
            "details": {"bsonType": "object"},
            # Same situation detected again in a later run -> same signature, no new alert.
            "signature": {"bsonType": "string"},
            "created_at": {"bsonType": "date"},
            "last_run_id": {"bsonType": "string"},
            "last_detected_at": {"bsonType": "date"},
            "run_ids": _string_list,
            "times_detected": {"bsonType": ["int", "long"], "minimum": 1},
        },
    }
}

ANALYSIS_RUN_SCHEMA = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": ["run_id", "started_at", "status", "rules_executed"],
        "properties": {
            "run_id": {"bsonType": "string", "pattern": r"^RUN\d{3,}$"},
            "started_at": {"bsonType": "date"},
            "finished_at": {"bsonType": ["date", "null"]},
            "status": {"enum": list(RUN_STATUSES)},
            "triggered_by": {"bsonType": "string"},
            "transactions_examined": {"bsonType": ["int", "long"], "minimum": 0},
            "rules_executed": _string_list,
            "alerts_count": {"bsonType": ["int", "long"], "minimum": 0},
            "new_alerts": {"bsonType": ["int", "long"], "minimum": 0},
            "repeated_alerts": {"bsonType": ["int", "long"], "minimum": 0},
            "alerts_per_rule": {"bsonType": "object"},
            "thresholds": {"bsonType": "object"},  # rule settings used by this run
            "errors": _string_list,
        },
    }
}

USER_SCHEMA = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": ["username", "password_hash", "role", "active", "created_at"],
        "properties": {
            "username": {"bsonType": "string", "minLength": 3},
            "full_name": {"bsonType": ["string", "null"]},
            "password_hash": {"bsonType": "string"},
            "role": {"enum": list(ROLES)},
            "active": {"bsonType": "bool"},
            "created_at": {"bsonType": "date"},
            "last_login": {"bsonType": ["date", "null"]},
        },
    }
}

COLLECTIONS = {
    ALERTS: (ALERT_SCHEMA, [
        IndexModel([("alert_id", ASCENDING)], unique=True, name="uniq_alert_id"),
        IndexModel([("run_id", ASCENDING)], name="run"),
        IndexModel([("rule", ASCENDING), ("priority", ASCENDING), ("created_at", DESCENDING)], name="filters"),
        IndexModel([("signature", ASCENDING)], unique=True, name="uniq_signature"),
    ]),
    ANALYSIS_RUNS: (ANALYSIS_RUN_SCHEMA, [
        IndexModel([("run_id", ASCENDING)], unique=True, name="uniq_run_id"),
        IndexModel([("started_at", DESCENDING)], name="started"),
    ]),
    USERS: (USER_SCHEMA, [
        IndexModel([("username", ASCENDING)], unique=True, name="uniq_username"),
    ]),
}


def next_id(db: Database, name: str, prefix: str, width: int = 4) -> str:
    """Atomic sequence (findOneAndUpdate + $inc), e.g. next_id(db, "alerts", "ALT") -> "ALT0001"."""
    from pymongo import ReturnDocument

    counter = db[COUNTERS].find_one_and_update({"_id": name}, {"$inc": {"value": 1}},
                                              upsert=True, return_document=ReturnDocument.AFTER)
    return f"{prefix}{counter['value']:0{width}d}"


def ensure_collection(db: Database, name: str, validator: dict, indexes: list[IndexModel]) -> None:
    if name in db.list_collection_names():
        db.command("collMod", name, validator=validator, validationLevel="strict")
    else:
        db.create_collection(name, validator=validator, validationLevel="strict")
    db[name].create_indexes(indexes)


def ensure_all_collections(db: Database) -> None:
    """Create every collection with its validator and indexes. Safe to run twice."""
    ensure_transactions_collection(db)
    for name, (validator, indexes) in COLLECTIONS.items():
        ensure_collection(db, name, validator, indexes)
