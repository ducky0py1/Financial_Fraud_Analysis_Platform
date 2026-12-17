"""Create the MongoDB collections (validators + indexes) and the Neo4j constraints.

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
from mongo.collections import ensure_all_collections  # noqa: E402


def main() -> int:
    try:
        settings = load_settings()
    except ConfigError as exc:
        print(f"[FAIL] {exc}")
        return 1

    ensure_all_collections(get_database(settings))
    print("[OK]   MongoDB: transactions, alerts, analysis_runs and users collections with validators and indexes")

    try:
        with get_driver(settings) as driver:
            apply_schema(driver, settings.neo4j_database)
        print("[OK]   Neo4j: uniqueness constraints and indexes")
    except Exception as exc:  # noqa: BLE001 - MongoDB part stays usable without Neo4j
        print(f"[FAIL] Neo4j: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
