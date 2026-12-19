"""Shared types and helpers for the detection rules."""

from __future__ import annotations

import os
from dataclasses import asdict, dataclass, field, fields
from datetime import datetime, timedelta
from typing import Callable, Iterable, TypeVar


@dataclass(frozen=True)
class RuleSettings:
    """Thresholds of the three rules. Defaults come from the specification; each one can be
    changed in .env (R1_MIN_ACCOUNTS, R1_WINDOW_DAYS, ...) without touching the rule code."""
    r1_min_accounts: int = 3
    r1_window_days: int = 30
    r2_min_senders: int = 3
    r2_window_hours: int = 24
    r3_min_transfers: int = 3
    r3_window_hours: int = 24
    r3_max_transfers: int = 10

    @classmethod
    def from_env(cls, environ=None) -> "RuleSettings":
        """Read the thresholds from the environment (.env); missing ones keep their default."""
        if environ is None:
            from config import PROJECT_ROOT
            from dotenv import load_dotenv

            load_dotenv(PROJECT_ROOT / ".env", override=False)
            environ = os.environ
        values, errors = {}, []
        for f in fields(cls):
            name = f.name.upper()
            raw = str(environ.get(name, "")).strip()
            if not raw:
                continue
            try:
                values[f.name] = int(raw)
            except ValueError:
                errors.append(f"{name} must be a whole number (got {raw!r})")
        settings = cls(**values)
        errors += settings.problems()
        if errors:
            raise ValueError("Invalid rule threshold(s) in .env: " + "; ".join(errors) + ".")
        return settings

    def problems(self) -> list[str]:
        out = []
        for name in ("r1_min_accounts", "r2_min_senders", "r3_min_transfers"):
            if getattr(self, name) < 2:
                out.append(f"{name.upper()} must be at least 2")
        for name in ("r1_window_days", "r2_window_hours", "r3_window_hours"):
            if getattr(self, name) < 1:
                out.append(f"{name.upper()} must be at least 1")
        if self.r3_max_transfers < self.r3_min_transfers:
            out.append("R3_MAX_TRANSFERS must be at least R3_MIN_TRANSFERS")
        return out

    def as_dict(self) -> dict:
        return asdict(self)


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
