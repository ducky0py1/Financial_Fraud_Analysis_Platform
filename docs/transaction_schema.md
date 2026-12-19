# MongoDB model: `transactions` collection

MongoDB is the source of truth for every financial operation. One document = one transaction.
Examples: [sample_transaction.json](sample_transaction.json).

## Fields

| Field | Type | Required | Allowed values / format | Notes |
|---|---|---|---|---|
| `transaction_id` | string | yes | `TRX` + at least 3 digits (`TRX001`) | Unique (unique index). |
| `sender_account` | string | yes | `ACC` + digits | Account that initiates the operation. For a deposit, the account credited. |
| `receiver_account` | string | transfer only | `ACC` + digits | Must differ from `sender_account`. Empty for other types. |
| `beneficiary_id` | string | transfer, payment | `BEN` + digits | Registered beneficiary (person for a transfer, merchant for a payment). |
| `device_id` | string | yes | `DEV` + digits | Phone, computer or ATM used. |
| `amount` | number | yes | `0 < amount ≤ 1 000 000` | Stored as a double. |
| `currency` | string | yes | `MAD`, `EUR`, `USD` | The dataset uses MAD. |
| `timestamp` | date | yes | ISO 8601 in JSON files | Converted to a real BSON date on insert, so date operators (`$dateTrunc`, ranges) work. |
| `transaction_type` | string | yes | `transfer`, `payment`, `withdrawal`, `deposit` | |
| `status` | string | yes | `completed`, `pending`, `failed` | |
| `channel` | string | yes | `web`, `mobile`, `atm`, `branch` | Added to enrich the analysis. |
| `location` | string | no | city name | Added to enrich the analysis. |

### Counterpart rules per type

| Type | `receiver_account` | `beneficiary_id` |
|---|---|---|
| transfer | required | required |
| payment | empty | required (merchant) |
| withdrawal | empty | empty |
| deposit | empty | empty |

## Validation (two layers)

1. **Python** (`mongo/schema.py`, `validate_transaction`) checks each document before insertion and returns
   readable messages that the admin interface can display.
2. **MongoDB** rejects any document that still breaks the schema, thanks to a `$jsonSchema` validator
   installed on the collection (`validationLevel: strict`). This is one of the MongoDB-specific features
   used by the project.

## Indexes

| Name | Keys | Used by |
|---|---|---|
| `uniq_transaction_id` | `transaction_id` (unique) | duplicate detection, CRUD |
| `sender_time` | `sender_account`, `timestamp` desc | account history, rule R3 |
| `device_time` | `device_id`, `timestamp` desc | rule R1 (shared device) |
| `beneficiary_time` | `beneficiary_id`, `timestamp` desc | rule R2 (common beneficiary) |
| `time` | `timestamp` desc | period filters, dashboard |

## Other collections

All collections get a `$jsonSchema` validator and their indexes from `python scripts/init_databases.py`
(code: `mongo/collections.py`).

### `alerts`

| Field | Type | Notes |
|---|---|---|
| `alert_id` | string `ALT…` | unique |
| `run_id` | string `RUN…` | analysis that produced the alert |
| `rule` | `R1`, `R2`, `R3` | |
| `priority` | `high`, `medium`, `low` | |
| `description` | string | plain-language explanation of why the alert was raised |
| `entities` | object | `accounts`, `devices`, `beneficiaries`, `transactions` (lists of ids) |
| `signature` | string | identical when the same situation is detected again in a later run |
| `created_at` | date | |

Indexes: unique `alert_id`; `run_id`; (`rule`, `priority`, `created_at`) for the combined filters; `signature`.

### `analysis_runs`

| Field | Type | Notes |
|---|---|---|
| `run_id` | string `RUN…` | unique |
| `started_at`, `finished_at` | date | |
| `status` | `running`, `completed`, `failed` | |
| `triggered_by` | string | username |
| `transactions_examined` | int | |
| `rules_executed` | list of strings | |
| `alerts_count` | int | |
| `errors` | list of strings | |

### `users`

| Field | Type | Notes |
|---|---|---|
| `username` | string | unique |
| `password_hash` | string | never the plain password |
| `role` | `admin`, `analyst` | |
| `active` | bool | |
| `created_at`, `last_login` | date | |
