"""Import a JSON or CSV file of transactions into MongoDB.

Usage:  python scripts/import_transactions.py [path]           (default: data/generated/transactions.json)
        python scripts/import_transactions.py --reset [path]   (first delete all transactions, alerts and
                                                                analyses in MongoDB and Neo4j: demo reset)

Writes an import report next to the file (<name>.import_report.json).
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from config import ConfigError, load_settings  # noqa: E402
from mongo.client import get_database  # noqa: E402
from graph.client import get_driver  # noqa: E402
from graph.sync import project_transactions, reset_graph  # noqa: E402
from mongo.collections import ALERTS, ANALYSIS_RUNS, COUNTERS  # noqa: E402
from logging_setup import setup_logging  # noqa: E402
from mongo.importer import import_transactions, read_file, write_report  # noqa: E402
from mongo.schema import TRANSACTIONS  # noqa: E402


def main() -> int:
    args = [a for a in sys.argv[1:] if a != "--reset"]
    reset = "--reset" in sys.argv[1:]
    path = Path(args[0]) if args else ROOT / "data" / "generated" / "transactions.json"
    if not path.exists():
        print(f"[FAIL] File not found: {path}. Generate it first with: python -m data.generator")
        return 1
    try:
        settings = load_settings()
    except ConfigError as exc:
        print(f"[FAIL] {exc}")
        return 1

    setup_logging()
    rows = read_file(path)
    db = get_database(settings)
    if reset:
        for name in (TRANSACTIONS, ALERTS, ANALYSIS_RUNS, COUNTERS):
            db[name].delete_many({})
        with get_driver(settings) as driver:
            reset_graph(driver, settings.neo4j_database)
        print("[OK]   Transactions, alerts and analyses deleted (users kept), graph emptied")
    # The command line is used by the administrator; the web interface will check the logged-in role.
    report = import_transactions(db, rows, role="admin")
    report_path = path.with_suffix(".import_report.json")
    write_report(report, report_path)

    print(f"[OK]   {report.summary()}")
    for rej in report.rejected[:10]:
        print(f"       row {rej.line} ({rej.transaction_id}): {'; '.join(rej.errors)}")
    if len(report.rejected) > 10:
        print(f"       ... {len(report.rejected) - 10} more")
    print(f"       Full report: {report_path}")

    # Immediate projection of the new transactions into Neo4j.
    if report.inserted_ids:
        docs = list(db[TRANSACTIONS].find({"transaction_id": {"$in": report.inserted_ids}}, {"_id": 0}))
        try:
            with get_driver(settings) as driver:
                project_transactions(driver, docs, settings.neo4j_database)
            print(f"[OK]   {len(docs)} new transactions projected into Neo4j")
        except Exception as exc:  # noqa: BLE001
            print(f"[FAIL] Neo4j was not updated: {exc}. Run scripts/sync_graph.py once Neo4j is available.")
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
