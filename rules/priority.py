"""Priority of each alert.

| Situation | Priority |
|---|---|
| R1 or R2 exactly at the threshold (e.g. 3 accounts) | low |
| R1 or R2 above the threshold | medium |
| R3 chain at the threshold (3 transfers) | medium |
| R3 chain longer than the threshold | high |
| an account or device of the alert is also involved in an alert of another rule | high |

A priority ranks alerts for the analyst; it is not a probability of fraud.
"""

from __future__ import annotations

from rules.base import Detection, RuleSettings

ORDER = {"low": 0, "medium": 1, "high": 2}


def base_priority(d: Detection, settings: RuleSettings) -> str:
    threshold = {"R1": settings.r1_min_accounts, "R2": settings.r2_min_senders,
                 "R3": settings.r3_min_transfers}[d.rule]
    if d.rule == "R3":
        return "high" if d.size > threshold else "medium"
    return "medium" if d.size > threshold else "low"


def assign_priorities(detections: list[Detection], settings: RuleSettings = RuleSettings()) -> list[Detection]:
    for d in detections:
        d.priority = base_priority(d, settings)
        others = [o for o in detections if o.rule != d.rule]
        overlap = [o.rule for o in others
                   if set(o.accounts) & set(d.accounts) or set(o.devices) & set(d.devices)]
        if overlap:
            d.priority = "high"
            d.details["also_detected_by"] = sorted(set(overlap))
            d.description += f" The same accounts are also involved in rule(s) {', '.join(sorted(set(overlap)))}."
    return detections
