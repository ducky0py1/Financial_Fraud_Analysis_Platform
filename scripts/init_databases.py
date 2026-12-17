"""Create the MongoDB collection (validator + indexes) and the Neo4j constraints.

Usage:  python scripts/init_databases.py
Safe to run several times.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config import ConfigError, load_settings  # noqa: E402
from graph.client import get_driver  # noqa: E402
from graph.schema import apply_schema  # noqa: E402
from mongo.client import get_database  # noqa: E402
from mongo.schema import ensure_transactions_collection  # noqa: E402


def main() -> int:
    try:
        settings = load_settings()
    except ConfigError as exc:
        print(f"[FAIL] {exc}")
        return 1

    ensure_transactions_collection(get_database(settings))
    print("[OK]   MongoDB: 'transactions' collection with validator and indexes")

    with get_driver(settings) as driver:
        apply_schema(driver, settings.neo4j_database)
    print("[OK]   Neo4j: uniqueness constraints and indexes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
