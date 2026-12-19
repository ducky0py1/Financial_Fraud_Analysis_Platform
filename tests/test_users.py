import mongomock
import pytest

from app.permissions import can_access, pages_for
from mongo.collections import USERS
from mongo.users import (UserError, authenticate, create_user, list_users, reset_password, set_active, set_role)


@pytest.fixture
def db():
    database = mongomock.MongoClient()["test"]
    database[USERS].create_index("username", unique=True)
    return database


def test_password_is_hashed_never_stored_in_clear(db):
    create_user(db, "sakura", "S3cret-pass", "admin")
    stored = db[USERS].find_one({"username": "sakura"})
    assert stored["password_hash"] != "S3cret-pass" and stored["password_hash"].startswith("$2")


def test_login_success_and_failures(db):
    create_user(db, "ana", "analyst-pass", "analyst")
    user = authenticate(db, "ana", "analyst-pass")
    assert user["role"] == "analyst" and "password_hash" not in user and user["last_login"]
    assert authenticate(db, "ana", "wrong-pass") is None
    assert authenticate(db, "nobody", "analyst-pass") is None


def test_inactive_user_cannot_log_in(db):
    create_user(db, "boss", "admin-pass1", "admin")
    create_user(db, "ana", "analyst-pass", "analyst")
    set_active(db, "ana", False)
    assert authenticate(db, "ana", "analyst-pass") is None


def test_validation_and_duplicates(db):
    with pytest.raises(UserError, match="at least 8"):
        create_user(db, "ana", "short", "analyst")
    with pytest.raises(UserError, match="Role"):
        create_user(db, "ana", "long-enough", "superuser")
    create_user(db, "ana", "long-enough", "analyst")
    with pytest.raises(UserError, match="already exists"):
        create_user(db, "ana", "long-enough", "analyst")


def test_last_admin_cannot_be_removed(db):
    create_user(db, "boss", "admin-pass1", "admin")
    with pytest.raises(UserError, match="at least one active administrator"):
        set_role(db, "boss", "analyst")
    with pytest.raises(UserError, match="at least one active administrator"):
        set_active(db, "boss", False)


def test_reset_password(db):
    create_user(db, "ana", "analyst-pass", "analyst")
    reset_password(db, "ana", "new-password")
    assert authenticate(db, "ana", "new-password") and not authenticate(db, "ana", "analyst-pass")
    assert [u["username"] for u in list_users(db)] == ["ana"]


def test_role_permissions():
    assert can_access("admin", "users") and can_access("admin", "transactions")
    assert can_access("analyst", "alerts") and can_access("analyst", "analyses")
    assert not can_access("analyst", "users") and not can_access("analyst", "transactions")
    assert not can_access(None, "dashboard")
    assert pages_for("analyst") == ["dashboard", "alerts", "network", "analyses"]


def test_full_name_is_optional_and_editable():
    import mongomock

    from mongo.users import authenticate, create_user, display_name, set_full_name

    db = mongomock.MongoClient()["names"]
    create_user(db, "zaineb", "a-good-pass-1", "admin", "  Zaineb LAAROUSSI ")
    create_user(db, "ana", "a-good-pass-1", "analyst")
    user = authenticate(db, "zaineb", "a-good-pass-1")
    assert user["full_name"] == "Zaineb LAAROUSSI" and display_name(user) == "Zaineb LAAROUSSI"
    assert display_name(authenticate(db, "ana", "a-good-pass-1")) == "ana"
    set_full_name(db, "ana", "Analyst One")
    assert display_name(authenticate(db, "ana", "a-good-pass-1")) == "Analyst One"
    set_full_name(db, "ana", "")
    assert authenticate(db, "ana", "a-good-pass-1")["full_name"] is None
