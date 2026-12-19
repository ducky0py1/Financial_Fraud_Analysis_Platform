"""MongoDB connection helper."""

from __future__ import annotations

from pymongo import MongoClient
from pymongo.database import Database

from config import Settings


def get_client(settings: Settings, timeout_ms: int = 3000) -> MongoClient:
    return MongoClient(settings.mongo_uri, serverSelectionTimeoutMS=timeout_ms)


def get_database(settings: Settings, client: MongoClient | None = None) -> Database:
    client = client or get_client(settings)
    return client[settings.mongo_db_name]
