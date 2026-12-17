"""Shared types and helpers for the detection rules."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Callable, Iterable, TypeVar


@dataclass(frozen=True)
class RuleSettings:
    """Thresholds of the three rules (values from the specification, to be made configurable)."""
    r1_min_accounts: int = 3
    r1_window_days: int = 30
    r2_min_senders: int = 3
    r2_window_hours: int = 24
    r3_min_transfers: int = 3
    r3_window_hours: int = 24
    r3_max_transfers: int = 10


@dataclass
class Detection:
    rule: str
    signature: str              # identifies the same situation across analyses
    description: str            # plain-language explanation shown to the analyst
    size: int                   # number of accounts (R1, R2) or transfers (R3) involved
    accounts: list[str] = field(default_factory=list)
    devices: list[str] = field(default_factory=list)
    beneficiaries: list[str] = field(default_factory=list)
    transactions: list[str] = field(default_factory=list)
    details: dict = field(default_factory=dict)
    priority: str = "low"

    @property
    def entities(self) -> dict:
        return {"accounts": self.accounts, "devices": self.devices,
                "beneficiaries": self.beneficiaries, "transactions": self.transactions}


T = TypeVar("T")


def to_datetime(value) -> datetime:
    """Neo4j returns its own DateTime type; convert it to a standard Python datetime."""
    if isinstance(value, datetime):
        return value
    return value.to_native()


def dense_windows(events: list[T], when: Callable[[T], datetime], who: Callable[[T], str],
                  window: timedelta, minimum: int) -> list[list[T]]:
    """Group events into clusters where at least `minimum` distinct actors act within `window`.

    Events are sorted by time; every window [t, t + window] that contains at least
    `minimum` distinct actors is kept, and overlapping qualifying windows are merged,
    so one suspicious episode gives one cluster (and therefore one alert).
    """
    events = sorted(events, key=when)
    clusters: list[list[T]] = []
    for i, first in enumerate(events):
        end = when(first) + window
        members = [e for e in events[i:] if when(e) <= end]
        if len({who(e) for e in members}) < minimum:
            continue
        if clusters and when(members[0]) <= when(clusters[-1][-1]):
            known = {id(e) for e in clusters[-1]}
            clusters[-1].extend(e for e in members if id(e) not in known)
        else:
            clusters.append(list(members))
    return clusters


def unique(values: Iterable[str]) -> list[str]:
    return list(dict.fromkeys(values))
