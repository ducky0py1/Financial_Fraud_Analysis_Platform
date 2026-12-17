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

## Other collections (later sprints)

| Collection | Content |
|---|---|
| `alerts` | Rule, priority, explanation, entities involved, analysis run id |
| `analysis_runs` | History of each analysis execution |
| `users` | Login, hashed password, role (Admin / Analyst) |
