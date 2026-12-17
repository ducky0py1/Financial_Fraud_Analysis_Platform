"""MongoDB aggregation pipelines (analysis queries beyond CRUD).

Each function returns the list of result documents; the pipelines themselves
are kept in module-level builders so they can be shown in the report and
reused by the Streamlit dashboard.

Failed transactions are excluded from money totals (no money actually moved).
"""

from __future__ import annotations

from pymongo.database import Database

from mongo.schema import TRANSACTIONS

NOT_FAILED = {"status": {"$ne": "failed"}}


def amount_per_account_pipeline(limit: int = 10) -> list[dict]:
    """1. Total amount sent per account, with number and average of operations."""
    return [
        {"$match": {**NOT_FAILED, "transaction_type": {"$in": ["transfer", "payment"]}}},
        {"$group": {"_id": "$sender_account", "total_sent": {"$sum": "$amount"},
                    "operations": {"$sum": 1}, "average": {"$avg": "$amount"}}},
        {"$sort": {"total_sent": -1}},
        {"$limit": limit},
        {"$project": {"_id": 0, "account": "$_id", "total_sent": {"$round": ["$total_sent", 2]},
                      "operations": 1, "average": {"$round": ["$average", 2]}}},
    ]


def transactions_per_day_pipeline() -> list[dict]:
    """2. Number of transactions and amount per day (uses the BSON date type with $dateTrunc)."""
    return [
        {"$group": {"_id": {"$dateTrunc": {"date": "$timestamp", "unit": "day"}},
                    "transactions": {"$sum": 1},
                    "amount": {"$sum": {"$cond": [{"$eq": ["$status", "failed"]}, 0, "$amount"]}}}},
        {"$sort": {"_id": 1}},
        {"$project": {"_id": 0, "day": {"$dateToString": {"date": "$_id", "format": "%Y-%m-%d"}},
                      "transactions": 1, "amount": {"$round": ["$amount", 2]}}},
    ]


def top_beneficiaries_pipeline(limit: int = 10) -> list[dict]:
    """3. Beneficiaries receiving money from the largest number of distinct accounts."""
    return [
        {"$match": {**NOT_FAILED, "beneficiary_id": {"$exists": True}}},
        {"$group": {"_id": "$beneficiary_id", "senders": {"$addToSet": "$sender_account"},
                    "total_received": {"$sum": "$amount"}, "operations": {"$sum": 1}}},
        {"$addFields": {"distinct_senders": {"$size": "$senders"}}},
        {"$sort": {"distinct_senders": -1, "total_received": -1}},
        {"$limit": limit},
        {"$project": {"_id": 0, "beneficiary": "$_id", "distinct_senders": 1, "operations": 1,
                      "total_received": {"$round": ["$total_received", 2]}}},
    ]


def most_active_accounts_pipeline(limit: int = 10) -> list[dict]:
    """4. Most active accounts, with the number of distinct devices and channels they used."""
    return [
        {"$group": {"_id": "$sender_account", "operations": {"$sum": 1},
                    "devices": {"$addToSet": "$device_id"}, "channels": {"$addToSet": "$channel"},
                    "last_operation": {"$max": "$timestamp"}}},
        {"$sort": {"operations": -1, "_id": 1}},
        {"$limit": limit},
        {"$project": {"_id": 0, "account": "$_id", "operations": 1,
                      "distinct_devices": {"$size": "$devices"}, "channels": 1, "last_operation": 1}},
    ]


def breakdown_pipeline() -> list[dict]:
    """5. Breakdown by type, status, channel and amount range in a single query ($facet + $bucket)."""
    return [
        {"$facet": {
            "by_type": [
                {"$group": {"_id": "$transaction_type", "count": {"$sum": 1}, "amount": {"$sum": "$amount"}}},
                {"$sort": {"count": -1}},
            ],
            "by_status": [{"$sortByCount": "$status"}],
            "by_channel": [{"$sortByCount": "$channel"}],
            "by_amount_range": [
                {"$bucket": {"groupBy": "$amount", "boundaries": [0, 500, 2000, 5000, 10000, 1_000_001],
                             "output": {"count": {"$sum": 1}}}},
            ],
        }},
    ]


def night_activity_pipeline(start_hour: int = 0, end_hour: int = 5) -> list[dict]:
    """6. Accounts operating at night (00:00-05:59), a common risk indicator."""
    return [
        {"$addFields": {"hour": {"$hour": "$timestamp"}}},
        {"$match": {"hour": {"$gte": start_hour, "$lte": end_hour}, **NOT_FAILED}},
        {"$group": {"_id": "$sender_account", "night_operations": {"$sum": 1}, "amount": {"$sum": "$amount"}}},
        {"$match": {"night_operations": {"$gte": 2}}},
        {"$sort": {"night_operations": -1, "amount": -1}},
        {"$project": {"_id": 0, "account": "$_id", "night_operations": 1, "amount": {"$round": ["$amount", 2]}}},
    ]


PIPELINES = {
    "amount_per_account": amount_per_account_pipeline,
    "transactions_per_day": transactions_per_day_pipeline,
    "top_beneficiaries": top_beneficiaries_pipeline,
    "most_active_accounts": most_active_accounts_pipeline,
    "breakdown": breakdown_pipeline,
    "night_activity": night_activity_pipeline,
}


def run(db: Database, name: str, **params) -> list[dict]:
    return list(db[TRANSACTIONS].aggregate(PIPELINES[name](**params)))
