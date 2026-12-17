# Fictitious dataset

`python -m data.generator` produces 500 transactions in `data/generated/`:

| File | Content |
|---|---|
| `transactions.json` | the 500 transactions (array of documents) |
| `transactions.csv` | the same data as CSV (empty cell = field not applicable) |
| `scenarios.json` | the suspicious scenarios injected on purpose, with their transaction ids |

The seed is fixed (`--seed 42`), so the same command always gives exactly the same files.
Use `--count` and `--seed` to produce other datasets.

## Ordinary activity

- 80 customers (`ACC001`–`ACC080`), each with 1 or 2 personal devices and 3 regular contacts.
- November 2026, amounts in MAD.
- Mix: about 40 % transfers, 30 % payments to 25 merchants (`BEN501`–`BEN525`), 15 % withdrawals, 10 % deposits.
- Withdrawals and deposits use ATMs (`DEV901`–`DEV910`) or branch terminals (`DEV951`–`DEV955`).
  These devices are shared by design, so rule R1 only looks at personal channels (web, mobile).
- Status: about 90 % completed, 6 % pending, 4 % failed.
- A person registered as beneficiary shares the number of their account (`ACC012` → `BEN012`).

## Injected scenarios

| Rule | Scenarios | Pattern |
|---|---|---|
| R1 shared device | 3 | one mobile device used by 3, 4 and 5 different accounts within a few days |
| R2 common beneficiary | 3 | 3, 4 and 5 unrelated accounts send 2,000–9,500 MAD to the same new beneficiary within 6 hours |
| R3 transfer chain | 3 | chains of 3, 4 and 5 successive transfers within a few hours, each intermediary keeping 1–7 % |
| R1 + R3 | 1 | three mule accounts operated from the same device pass money along a chain |

Accounts `ACC101` and above only exist in these scenarios (mule accounts). Each scenario uses different
ordinary accounts, so two scenarios only share accounts when it is intended (the mule ring).
With seed 42, the ordinary activity triggers none of the three rules by accident (checked by `tests/test_generator.py`),
so every alert can be traced back to a scenario in `scenarios.json`.

## Import

```bash
python scripts/import_transactions.py                       # default: data/generated/transactions.json
python scripts/import_transactions.py my_file.csv           # JSON or CSV
```

Each row is validated (see [transaction_schema.md](transaction_schema.md)):

- valid rows are inserted;
- invalid rows are rejected with a clear message (row number, transaction id, reason);
- a transaction already in MongoDB, or repeated in the same file, is not inserted twice;
- a report `<file>.import_report.json` lists every rejected row.

Running the import twice is safe: the second run reports 500 duplicates and inserts nothing.
