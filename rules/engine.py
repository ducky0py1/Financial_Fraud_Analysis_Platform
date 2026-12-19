"""Run a complete analysis: execute R1, R2 and R3, set priorities, store the run and its alerts.

Each execution creates an `analysis_runs` document. Each detection becomes an alert in
`alerts`; when a later analysis finds the same situation (same signature), the existing
alert is updated (last_run_id, run_ids, times_detected) instead of being duplicated.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone

from neo4j import Driver
from pymongo.database import Database

from mongo.collections import ALERTS, ANALYSIS_RUNS, next_id
from mongo.schema import TRANSACTIONS
from rules import r1_shared_device, r2_common_beneficiary, r3_transfer_chain
from rules.base import Detection, RuleSettings
from rules.priority import assign_priorities

log = logging.getLogger("fraud_platform.analysis")

RULES = {
    "R1": r1_shared_device.detect,
    "R2": r2_common_beneficiary.detect,
    "R3": r3_transfer_chain.detect,
}


@dataclass
class AnalysisSummary:
    run_id: str
    status: str
    transactions_examined: int
    alerts_per_rule: dict[str, int] = field(default_factory=dict)
    priorities: dict[str, int] = field(default_factory=dict)
    new_alerts: int = 0
    repeated_alerts: int = 0
    errors: list[str] = field(default_factory=list)

    @property
    def alerts_count(self) -> int:
        return sum(self.alerts_per_rule.values())


def _store_alert(db: Database, d: Detection, run_id: str, now: datetime) -> bool:
    """Insert a new alert or update the existing one. Returns True if the alert is new."""
    existing = db[ALERTS].find_one({"signature": d.signature}, {"alert_id": 1})
    fields = {"priority": d.priority, "description": d.description, "entities": d.entities,
              "details": d.details, "last_run_id": run_id, "last_detected_at": now}
    if existing:
        db[ALERTS].update_one({"_id": existing["_id"]},
                              {"$set": fields, "$addToSet": {"run_ids": run_id}, "$inc": {"times_detected": 1}})
        return False
    db[ALERTS].insert_one({"alert_id": next_id(db, ALERTS, "ALT"), "run_id": run_id, "rule": d.rule,
                           "signature": d.signature, "created_at": now, "run_ids": [run_id],
                           "times_detected": 1, **fields})
    return True


def run_analysis(db: Database, driver: Driver, settings: RuleSettings = RuleSettings(),
                 database: str = "neo4j", triggered_by: str = "cli",
                 rules: list[str] | None = None) -> AnalysisSummary:
    """Run the rules; pass settings=RuleSettings.from_env() to use the thresholds of .env."""
    rules = rules or list(RULES)
    run_id = next_id(db, ANALYSIS_RUNS, "RUN", width=3)
    started = datetime.now(timezone.utc)
    examined = db[TRANSACTIONS].count_documents({})
    db[ANALYSIS_RUNS].insert_one({"run_id": run_id, "started_at": started, "finished_at": None,
                                  "status": "running", "triggered_by": triggered_by,
                                  "transactions_examined": examined, "rules_executed": rules,
                                  "alerts_count": 0, "errors": [],
                                  "thresholds": settings.as_dict()})
    summary = AnalysisSummary(run_id, "running", examined)
    try:
        detections: list[Detection] = []
        for code in rules:
            found = RULES[code](driver, settings, database)
            summary.alerts_per_rule[code] = len(found)
            detections.extend(found)
        assign_priorities(detections, settings)
        now = datetime.now(timezone.utc)
        for d in detections:
            if _store_alert(db, d, run_id, now):
                summary.new_alerts += 1
            else:
                summary.repeated_alerts += 1
            summary.priorities[d.priority] = summary.priorities.get(d.priority, 0) + 1
        summary.status = "completed"
    except Exception as exc:  # noqa: BLE001 - the run must be recorded as failed, not lost
        log.exception("Analysis %s failed", run_id)
        summary.status = "failed"
        summary.errors.append(str(exc))

    db[ANALYSIS_RUNS].update_one({"run_id": run_id}, {"$set": {
        "finished_at": datetime.now(timezone.utc), "status": summary.status,
        "alerts_count": summary.alerts_count, "new_alerts": summary.new_alerts,
        "repeated_alerts": summary.repeated_alerts, "alerts_per_rule": summary.alerts_per_rule,
        "errors": summary.errors}})
    log.info("Analysis %s %s: %s alerts", run_id, summary.status, summary.alerts_count)
    return summary
