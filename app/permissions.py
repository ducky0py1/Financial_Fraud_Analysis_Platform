"""Which page each role may open (checked on every page, not only hidden in the menu)."""

from __future__ import annotations

PAGES = {
    "dashboard": {"admin", "analyst"},
    "alerts": {"admin", "analyst"},
    "network": {"admin", "analyst"},
    "analyses": {"admin", "analyst"},     # history + launch an analysis
    "transactions": {"admin"},            # import and CRUD (sprint 5)
    "users": {"admin"},
}


def can_access(role: str | None, page: str) -> bool:
    return role in PAGES.get(page, set())


def pages_for(role: str | None) -> list[str]:
    return [page for page, roles in PAGES.items() if role in roles]
