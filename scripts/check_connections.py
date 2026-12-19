"""Check that MongoDB and Neo4j are reachable with the settings from .env.

Usage:  python scripts/check_connections.py
Exit code 0 if both databases answer, 1 otherwise.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config import ConfigError, load_settings  # noqa: E402


def check_mongo(settings) -> bool:
    from mongo.client import get_client

    try:
        client = get_client(settings)
        info = client.server_info()
        print(f"[OK]   MongoDB {info.get('version')} at {settings.mongo_uri} (database '{settings.mongo_db_name}')")
        return True
    except Exception as exc:  # noqa: BLE001 - report any connection problem
        print(f"[FAIL] MongoDB at {settings.mongo_uri}: {exc}")
        return False


def check_neo4j(settings) -> bool:
    from graph.client import get_driver

    try:
        with get_driver(settings) as driver:
            driver.verify_connectivity()
            records, _, _ = driver.execute_query(
                "CALL dbms.components() YIELD name, versions, edition "
                "RETURN name, versions[0] AS version, edition",
                database_=settings.neo4j_database,
            )
            row = records[0]
            print(f"[OK]   {row['name']} {row['version']} ({row['edition']}) at {settings.neo4j_uri}")
        return True
    except Exception as exc:  # noqa: BLE001
        print(f"[FAIL] Neo4j at {settings.neo4j_uri}: {exc}")
        return False


def main() -> int:
    try:
        settings = load_settings()
    except ConfigError as exc:
        print(f"[FAIL] {exc}")
        return 1
    ok_mongo = check_mongo(settings)
    ok_neo4j = check_neo4j(settings)
    return 0 if ok_mongo and ok_neo4j else 1


if __name__ == "__main__":
    sys.exit(main())
