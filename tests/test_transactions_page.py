"""Admin transactions page driven with Streamlit AppTest against the real databases.

Needs MongoDB and Neo4j (RUN_INTEGRATION=1). Both databases of .env are emptied and reloaded.
"""

import os

import pytest

pytestmark = pytest.mark.skipif(os.environ.get("RUN_INTEGRATION") != "1",
                                reason="needs MongoDB and Neo4j (RUN_INTEGRATION=1)")

PAGE = "../app/views/transactions.py"
ADMIN = {"username": "admin1", "role": "admin", "full_name": "Admin One"}


@pytest.fixture(scope="module")
def env():
    from pathlib import Path

    from config import load_settings
    from graph.client import get_driver
    from graph.sync import sync_all
    from mongo.client import get_database
    from mongo.collections import ensure_all_collections
    from mongo.importer import import_transactions, read_file
    from mongo.schema import TRANSACTIONS

    settings = load_settings()
    db, driver = get_database(settings), get_driver(settings)
    db[TRANSACTIONS].delete_many({})
    ensure_all_collections(db)
    rows = read_file(Path(__file__).resolve().parent.parent / "data" / "generated" / "transactions.json")[:20]
    import_transactions(db, rows)
    sync_all(db, driver, settings.neo4j_database, reset=True)
    yield db, driver, settings.neo4j_database
    driver.close()


def _page(user=ADMIN):
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(PAGE, default_timeout=30)
    at.session_state["user"] = user
    return at.run()


def _graph_has(driver, database, tx_id):
    records, _, _ = driver.execute_query("MATCH (t:Transaction {transaction_id: $id}) RETURN count(t) AS c",
                                         id=tx_id, database_=database)
    return records[0]["c"] == 1


def test_analyst_cannot_open_the_page(env):
    at = _page({"username": "ana", "role": "analyst"})
    assert any("do not have access" in e.value for e in at.error)
    assert not at.tabs


def test_create_from_the_form_updates_both_databases(env):
    db, driver, database = env
    at = _page()
    assert not at.exception
    inputs = {t.label: t for t in at.text_input}
    assert inputs["Transaction id"].value == "TRX0021"          # next free id
    # The "New transaction" form is the second one on the page (the first is the edit form, absent here).
    inputs["Sender account"].input("ACC001")
    inputs["Receiver account"].input("ACC002")
    inputs["Device"].input("DEV001")
    at.number_input[0].set_value(1250.5)
    at.button(key="FormSubmitter:new_tx-Create the transaction").click()
    at.run()
    assert not at.exception
    doc = db["transactions"].find_one({"transaction_id": "TRX0021"})
    assert doc["beneficiary_id"] == "BEN002" and doc["amount"] == 1250.5
    assert _graph_has(driver, database, "TRX0021")
    assert any("TRX0021 created" in s.value for s in at.success)


def test_invalid_form_is_refused(env):
    db, _, _ = env
    at = _page()
    inputs = {t.label: t for t in at.text_input}
    inputs["Sender account"].input("nope")
    inputs["Device"].input("DEV001")
    inputs["Receiver account"].input("ACC002")
    at.number_input[0].set_value(10.0)
    at.button(key="FormSubmitter:new_tx-Create the transaction").click()
    at.run()
    assert any("not created" in e.value for e in at.error)
    assert db["transactions"].count_documents({"sender_account": "nope"}) == 0
