"""Run a complete analysis (rules R1, R2, R3) and store the alerts.

Usage:  python scripts/run_analysis.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config import ConfigError, load_settings  # noqa: E402
from graph.client import get_driver  # noqa: E402
from logging_setup import setup_logging  # noqa: E402
from mongo.client import get_database  # noqa: E402
from mongo.collections import ALERTS  # noqa: E402
from rules.base import RuleSettings  # noqa: E402
from rules.engine import run_analysis  # noqa: E402

NAMES = {"R1": "shared device", "R2": "common beneficiary", "R3": "transfer chain"}


def main() -> int:
    setup_logging()
    try:
        settings = load_settings()
        thresholds = RuleSettings.from_env()
    except (ConfigError, ValueError) as exc:
        print(f"[FAIL] {exc}")
        return 1
    db = get_database(settings)
    with get_driver(settings) as driver:
        summary = run_analysis(db, driver, thresholds, database=settings.neo4j_database,
                               triggered_by="cli")

    print(f"       Thresholds: R1 {thresholds.r1_min_accounts} accounts / {thresholds.r1_window_days} days, "
          f"R2 {thresholds.r2_min_senders} senders / {thresholds.r2_window_hours} h, "
          f"R3 {thresholds.r3_min_transfers} transfers / {thresholds.r3_window_hours} h")
    if summary.status != "completed":
        print(f"[FAIL] Analysis {summary.run_id} failed: {'; '.join(summary.errors)}")
        return 1
    print(f"[OK]   Analysis {summary.run_id}: {summary.transactions_examined} transactions examined, "
          f"{summary.alerts_count} alerts ({summary.new_alerts} new, {summary.repeated_alerts} already known)")
    for code, count in summary.alerts_per_rule.items():
        print(f"       {code} {NAMES[code]:<20} {count}")
    print("       Priorities: " + ", ".join(f"{p} {n}" for p, n in sorted(summary.priorities.items())))
    for alert in db[ALERTS].find({"last_run_id": summary.run_id}).sort("alert_id", 1):
        print(f"       [{alert['priority']:<6}] {alert['alert_id']} {alert['rule']}: {alert['description']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
