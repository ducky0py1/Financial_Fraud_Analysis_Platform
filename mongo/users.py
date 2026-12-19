"""User accounts: creation, bcrypt password hashing, authentication, administration.

Plain passwords are never stored or logged; only the bcrypt hash is kept in MongoDB.
"""

from __future__ import annotations

import logging
import re
from datetime import datetime, timezone

import bcrypt
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

from mongo.collections import ROLES, USERS

log = logging.getLogger("fraud_platform.auth")

MIN_PASSWORD_LENGTH = 8
USERNAME_PATTERN = re.compile(r"^[a-zA-Z0-9_.-]{3,32}$")


class UserError(ValueError):
    pass


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def check_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


def validate_new_user(username: str, password: str, role: str) -> list[str]:
    errors = []
    if not USERNAME_PATTERN.match(username or ""):
        errors.append("Username must be 3 to 32 characters: letters, digits, '.', '_' or '-'.")
    if len(password or "") < MIN_PASSWORD_LENGTH:
        errors.append(f"Password must contain at least {MIN_PASSWORD_LENGTH} characters.")
    if role not in ROLES:
        errors.append(f"Role must be one of {', '.join(ROLES)}.")
    return errors


def public(user: dict | None) -> dict | None:
    """User document without its password hash (safe to keep in the session or display)."""
    if user is None:
        return None
    return {k: v for k, v in user.items() if k not in ("password_hash", "_id")}


def create_user(db: Database, username: str, password: str, role: str, full_name: str | None = None) -> dict:
    errors = validate_new_user(username, password, role)
    if errors:
        raise UserError(" ".join(errors))
    doc = {"username": username, "full_name": (full_name or "").strip() or None,
           "password_hash": hash_password(password), "role": role,
           "active": True, "created_at": datetime.now(timezone.utc), "last_login": None}
    try:
        db[USERS].insert_one(doc)
    except DuplicateKeyError:
        raise UserError(f"User '{username}' already exists.") from None
    log.info("User %s created with role %s", username, role)
    return public(doc)


def authenticate(db: Database, username: str, password: str) -> dict | None:
    """Return the user (without hash) if the credentials are right and the account is active."""
    user = db[USERS].find_one({"username": username})
    if not user or not user.get("active") or not check_password(password, user["password_hash"]):
        log.warning("Failed login for %r", username)
        return None
    now = datetime.now(timezone.utc)
    db[USERS].update_one({"_id": user["_id"]}, {"$set": {"last_login": now}})
    user["last_login"] = now
    log.info("User %s logged in", username)
    return public(user)


def list_users(db: Database) -> list[dict]:
    return [public(u) for u in db[USERS].find().sort("username", 1)]


def _update(db: Database, username: str, fields: dict) -> None:
    if db[USERS].update_one({"username": username}, {"$set": fields}).matched_count == 0:
        raise UserError(f"User '{username}' not found.")


def _active_admins(db: Database, excluding: str) -> int:
    return db[USERS].count_documents({"role": "admin", "active": True, "username": {"$ne": excluding}})


def set_role(db: Database, username: str, role: str) -> None:
    if role not in ROLES:
        raise UserError(f"Role must be one of {', '.join(ROLES)}.")
    if role != "admin" and _active_admins(db, username) == 0:
        raise UserError("The platform must keep at least one active administrator.")
    _update(db, username, {"role": role})


def set_active(db: Database, username: str, active: bool) -> None:
    if not active and _active_admins(db, username) == 0 and \
            db[USERS].count_documents({"username": username, "role": "admin"}):
        raise UserError("The platform must keep at least one active administrator.")
    _update(db, username, {"active": active})


def set_full_name(db: Database, username: str, full_name: str | None) -> None:
    """Name shown in the interface and in reports (the username stays the login)."""
    _update(db, username, {"full_name": (full_name or "").strip() or None})


def display_name(user: dict) -> str:
    return user.get("full_name") or user["username"]


def reset_password(db: Database, username: str, new_password: str) -> None:
    if len(new_password or "") < MIN_PASSWORD_LENGTH:
        raise UserError(f"Password must contain at least {MIN_PASSWORD_LENGTH} characters.")
    _update(db, username, {"password_hash": hash_password(new_password)})
