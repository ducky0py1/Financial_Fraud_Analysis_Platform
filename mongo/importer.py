"""Import transactions from a JSON or CSV file into MongoDB.

Each row is validated; valid rows are inserted, invalid rows are rejected with
a readable reason, and transactions already present (same transaction_id) are
skipped, so running the same import twice never creates duplicates.
"""

from __future__ import annotations

import csv
import io
import json
from dataclasses import dataclass, field
from pathlib import Path

from pymongo.database import Database
from pymongo.errors import BulkWriteError

from mongo.schema import TRANSACTIONS, normalize_transaction, validate_transaction

ADMIN_ROLE = "admin"


@dataclass
class RejectedRow:
    line: int                 # position in the file (1 = first transaction)
    transaction_id: str | None
    errors: list[str]


@dataclass
class ImportReport:
    total: int = 0
    inserted: int = 0
    inserted_ids: list[str] = field(default_factory=list)
    duplicates: list[str] = field(default_factory=list)
    rejected: list[RejectedRow] = field(default_factory=list)

    def summary(self) -> str:
        return (f"{self.total} rows read: {self.inserted} imported, "
                f"{len(self.duplicates)} duplicates skipped, {len(self.rejected)} rejected")


def read_file(path: str | Path) -> list[dict]:
    """Read a .json (array of objects) or .csv file into a list of dicts."""
    path = Path(path)
    return parse_content(path.name, path.read_bytes())


def parse_content(filename: str, content: bytes) -> list[dict]:
    """Same as read_file, for a file received as bytes (upload in the web interface)."""
    suffix = Path(filename).suffix.lower()
    text = content.decode("utf-8-sig")
    if suffix == ".json":
        data = json.loads(text)
        if not isinstance(data, list):
            raise ValueError("The JSON file must contain an array of transactions.")
        return data
    if suffix == ".csv":
        return [_csv_row(row) for row in csv.DictReader(io.StringIO(text, newline=""))]
    raise ValueError(f"Unsupported file type '{suffix}': use .json or .csv.")


def _csv_row(row: dict) -> dict:
    clean = {k.strip(): (v.strip() if isinstance(v, str) else v) for k, v in row.items() if k}
    clean = {k: (None if v == "" else v) for k, v in clean.items()}
    if clean.get("amount") is not None:
        try:
            clean["amount"] = float(clean["amount"])
        except ValueError:
            pass  # left as text: validation reports "must be a number"
    return clean


def import_transactions(db: Database, rows: list[dict], role: str = ADMIN_ROLE) -> ImportReport:
    """Validate and insert rows. Only an administrator may import."""
    if role != ADMIN_ROLE:
        raise PermissionError("Only an administrator can import transactions.")

    report = ImportReport(total=len(rows))
    valid: list[dict] = []
    seen_in_file: set[str] = set()

    for line, row in enumerate(rows, start=1):
        tid = row.get("transaction_id") if isinstance(row, dict) else None
        errors = validate_transaction(row)
        if errors:
            report.rejected.append(RejectedRow(line, tid, errors))
            continue
        if tid in seen_in_file:
            report.rejected.append(RejectedRow(line, tid, [f"Duplicate of an earlier row in the same file ({tid})."]))
            continue
        seen_in_file.add(tid)
        valid.append(normalize_transaction(row))

    collection = db[TRANSACTIONS]
    existing = {
        d["transaction_id"]
        for d in collection.find({"transaction_id": {"$in": [d["transaction_id"] for d in valid]}},
                                 {"transaction_id": 1, "_id": 0})
    }
    report.duplicates = [d["transaction_id"] for d in valid if d["transaction_id"] in existing]
    to_insert = [d for d in valid if d["transaction_id"] not in existing]

    if to_insert:
        try:
            collection.insert_many(to_insert, ordered=False)
            report.inserted_ids = [d["transaction_id"] for d in to_insert]
        except BulkWriteError as exc:
            # Inserted concurrently by someone else (unique index) or refused by the validator.
            failed = {}
            for err in exc.details.get("writeErrors", []):
                doc = to_insert[err["index"]]
                failed[doc["transaction_id"]] = err
            for tid, err in failed.items():
                if err.get("code") == 11000:
                    report.duplicates.append(tid)
                else:
                    report.rejected.append(RejectedRow(0, tid, [f"Refused by MongoDB: {err.get('errmsg')}"]))
            report.inserted_ids = [d["transaction_id"] for d in to_insert if d["transaction_id"] not in failed]
    report.inserted = len(report.inserted_ids)
    return report


def write_report(report: ImportReport, path: str | Path) -> None:
    """Save the import report as JSON (list of errors for the administrator)."""
    Path(path).write_text(json.dumps({
        "summary": report.summary(),
        "total": report.total,
        "inserted": report.inserted,
        "duplicates": report.duplicates,
        "rejected": [r.__dict__ for r in report.rejected],
    }, indent=2, ensure_ascii=False), encoding="utf-8")
