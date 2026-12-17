"""Project all MongoDB transactions into Neo4j.

Usage:  python scripts/sync_graph.py           (create / update, safe to run several times)
        python scripts/sync_graph.py --reset   (empty the graph first, then rebuild it)
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config import ConfigError, load_settings  # noqa: E402
from graph.client import get_driver  # noqa: E402
from graph.sync import sync_all  # noqa: E402
from mongo.client import get_database  # noqa: E402
from mongo.schema import TRANSACTIONS  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Project MongoDB transactions into Neo4j.")
    parser.add_argument("--reset", action="store_true", help="delete the existing graph before rebuilding it")
    args = parser.parse_args()
    try:
        settings = load_settings()
    except ConfigError as exc:
        print(f"[FAIL] {exc}")
        return 1

    db = get_database(settings)
    in_mongo = db[TRANSACTIONS].count_documents({})
    with get_driver(settings) as driver:
        report = sync_all(db, driver, settings.neo4j_database, reset=args.reset)
    print(f"[OK]   {report.summary()}")
    in_graph = report.nodes["Transaction"]
    if in_graph != in_mongo:
        print(f"[WARN] MongoDB has {in_mongo} transactions but Neo4j has {in_graph} Transaction nodes."
              " Run with --reset to rebuild the graph.")
        return 1
    print(f"[OK]   MongoDB and Neo4j both contain {in_mongo} transactions")
    return 0


if __name__ == "__main__":
    sys.exit(main())
