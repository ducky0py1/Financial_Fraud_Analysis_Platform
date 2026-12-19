import json
from pathlib import Path

import mongomock
import pytest

from mongo.importer import import_transactions, read_file
from mongo.schema import TRANSACTIONS

SAMPLES = json.loads((Path(__file__).parent.parent / "docs" / "sample_transaction.json").read_text(encoding="utf-8"))


@pytest.fixture
def db():
    database = mongomock.MongoClient()["test"]
    database[TRANSACTIONS].create_index("transaction_id", unique=True)
    return database


def test_imports_valid_rows_and_converts_timestamps(db):
    report = import_transactions(db, SAMPLES)
    assert report.inserted == 3 and not report.rejected and not report.duplicates
    stored = db[TRANSACTIONS].find_one({"transaction_id": "TRX001"})
    assert stored["timestamp"].year == 2026


def test_second_import_does_not_duplicate(db):
    import_transactions(db, SAMPLES)
    report = import_transactions(db, SAMPLES)
    assert report.inserted == 0
    assert sorted(report.duplicates) == ["TRX001", "TRX002", "TRX003"]
    assert db[TRANSACTIONS].count_documents({}) == 3


def test_invalid_rows_are_rejected_with_a_message_and_valid_rows_still_imported(db):
    broken = dict(SAMPLES[0], transaction_id="TRX004")
    del broken["device_id"]
    report = import_transactions(db, SAMPLES + [broken])
    assert report.inserted == 3
    assert len(report.rejected) == 1
    assert report.rejected[0].line == 4
    assert "Missing required field 'device_id'" in report.rejected[0].errors[0]


def test_duplicate_inside_the_same_file_is_rejected(db):
    report = import_transactions(db, SAMPLES + [SAMPLES[0]])
    assert report.inserted == 3
    assert "Duplicate of an earlier row" in report.rejected[0].errors[0]


def test_only_admin_can_import(db):
    with pytest.raises(PermissionError):
        import_transactions(db, SAMPLES, role="analyst")


def test_reads_csv_with_empty_optional_fields(tmp_path):
    csv_file = tmp_path / "t.csv"
    csv_file.write_text(
        "transaction_id,sender_account,receiver_account,beneficiary_id,device_id,amount,currency,"
        "timestamp,transaction_type,status,channel,location\n"
        "TRX010,ACC001,,BEN501,DEV001,99.5,MAD,2026-11-02T09:00:00,payment,completed,web,Rabat\n",
        encoding="utf-8",
    )
    rows = read_file(csv_file)
    assert rows[0]["amount"] == 99.5 and rows[0]["receiver_account"] is None


def test_uploaded_content_is_parsed_like_a_file():
    from mongo.importer import parse_content

    rows = parse_content("x.csv", "transaction_id,amount,receiver_account\nTRX0001,12.5,\n".encode("utf-8-sig"))
    assert rows == [{"transaction_id": "TRX0001", "amount": 12.5, "receiver_account": None}]
    assert parse_content("x.json", b'[{"transaction_id": "TRX0001"}]') == [{"transaction_id": "TRX0001"}]


def test_unreadable_uploads_give_a_clear_message():
    import json

    import pytest

    from mongo.importer import parse_content

    with pytest.raises(ValueError, match="Unsupported file type '.xlsx'"):
        parse_content("data.xlsx", b"...")
    with pytest.raises(ValueError, match="must contain an array of transactions"):
        parse_content("x.json", b'{"transaction_id": "TRX0001"}')
    with pytest.raises(json.JSONDecodeError):
        parse_content("x.json", b"[not json")
