"""Check that the Neo4j graph matches MongoDB, and repair it on request.

Usage:  python scripts/check_consistency.py [--repair]
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config import ConfigError, load_settings  # noqa: E402
from graph.client import get_driver  # noqa: E402
from graph.consistency import check  # noqa: E402
from graph.sync import sync_all  # noqa: E402
from logging_setup import setup_logging  # noqa: E402
from mongo.client import get_database  # noqa: E402


def show(report) -> None:
    print(("[OK]   " if report.ok else "[DIFF] ") + report.summary())
    for tx in report.missing_in_graph[:20]:
        print(f"       missing in Neo4j: {tx}")
    for tx in report.extra_in_graph[:20]:
        print(f"       only in Neo4j:    {tx}")
    for tx, fields in list(report.different.items())[:20]:
        print(f"       different:        {tx} ({', '.join(fields)})")


def main() -> int:
    setup_logging()
    try:
        settings = load_settings()
    except ConfigError as exc:
        print(f"[FAIL] {exc}")
        return 1
    db = get_database(settings)
    with get_driver(settings) as driver:
        report = check(db, driver, settings.neo4j_database)
        show(report)
        if not report.ok and "--repair" in sys.argv[1:]:
            print("       Rebuilding the graph from MongoDB...")
            sync_all(db, driver, settings.neo4j_database, reset=True)
            report = check(db, driver, settings.neo4j_database)
            show(report)
    return 0 if report.ok else 2


if __name__ == "__main__":
    sys.exit(main())
