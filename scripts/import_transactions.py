"""Import a JSON or CSV file of transactions into MongoDB.

Usage:  python scripts/import_transactions.py [path]   (default: data/generated/transactions.json)

Writes an import report next to the file (<name>.import_report.json).
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from config import ConfigError, load_settings  # noqa: E402
from mongo.client import get_database  # noqa: E402
from mongo.importer import import_transactions, read_file, write_report  # noqa: E402


def main() -> int:
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data" / "generated" / "transactions.json"
    if not path.exists():
        print(f"[FAIL] File not found: {path}. Generate it first with: python -m data.generator")
        return 1
    try:
        settings = load_settings()
    except ConfigError as exc:
        print(f"[FAIL] {exc}")
        return 1

    rows = read_file(path)
    # The command line is used by the administrator; the web interface will check the logged-in role.
    report = import_transactions(get_database(settings), rows, role="admin")
    report_path = path.with_suffix(".import_report.json")
    write_report(report, report_path)

    print(f"[OK]   {report.summary()}")
    for rej in report.rejected[:10]:
        print(f"       row {rej.line} ({rej.transaction_id}): {'; '.join(rej.errors)}")
    if len(report.rejected) > 10:
        print(f"       ... {len(report.rejected) - 10} more")
    print(f"       Full report: {report_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
