"""Streamlit app: login gate, role-based pages and the network drawing (no real database needed)."""

from __future__ import annotations

import mongomock
import pytest
from streamlit.testing.v1 import AppTest

from app import data, network
from app.permissions import can_access, pages_for
from mongo.users import create_user

APP = "../app/streamlit_app.py"


@pytest.fixture
def db(monkeypatch):
    database = mongomock.MongoClient()["app_test"]
    create_user(database, "admin1", "admin-pass-1", "admin")
    create_user(database, "ana", "analyst-pass-1", "analyst")
    monkeypatch.setattr(data, "database", lambda: database)
    return database


def _login(at: AppTest, username: str, password: str) -> AppTest:
    at.text_input[0].input(username)
    at.text_input[1].input(password)
    at.button[0].click()
    return at.run()


def test_login_page_is_shown_first(db):
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception
    assert [t.label for t in at.text_input] == ["Username", "Password"]
    assert "user" not in at.session_state


def test_wrong_password_is_refused(db):
    at = _login(AppTest.from_file(APP, default_timeout=30).run(), "admin1", "wrong-password")
    assert "user" not in at.session_state
    assert any("Wrong username or password" in e.value for e in at.error)


def test_disabled_account_is_refused(db):
    db["users"].update_one({"username": "ana"}, {"$set": {"active": False}})
    at = _login(AppTest.from_file(APP, default_timeout=30).run(), "ana", "analyst-pass-1")
    assert "user" not in at.session_state


def test_good_password_opens_a_session(db):
    at = AppTest.from_file(APP, default_timeout=30).run()
    at.text_input[0].input("ana")
    at.text_input[1].input("analyst-pass-1")
    at.button[0].click()
    try:
        at.run()
    except Exception:  # noqa: BLE001 - the dashboard needs Neo4j; only the session matters here
        pass
    assert at.session_state["user"] == {"username": "ana", "role": "analyst", "full_name": None}


def test_roles():
    assert pages_for("analyst") == ["dashboard", "alerts", "network", "analyses"]
    assert can_access("admin", "users") and can_access("admin", "transactions")
    assert not can_access("analyst", "users") and not can_access("analyst", "transactions")
    assert not can_access(None, "dashboard")


def test_network_html_marks_flagged_entities():
    graph = {"nodes": [{"id": "ACC001", "kind": "account", "transactions": 2},
                       {"id": "ACC002", "kind": "account", "transactions": 1},
                       {"id": "DEV001", "kind": "device", "transactions": 2}],
             "edges": [{"source": "ACC001", "target": "ACC002", "kind": "transfer", "transactions": ["TRX1"],
                        "amount": 10.0},
                       {"source": "ACC001", "target": "DEV001", "kind": "device", "transactions": ["TRX1"],
                        "amount": 10.0}]}
    page = network.build_html(graph, {"BEN002": "high"}, {"TRX1"})
    assert "vis-network" in page or "vis.Network" in page
    assert network.COLORS["flagged"] in page      # BEN002 is drawn as the receiving account ACC002
    assert network.SUSPICIOUS in page
