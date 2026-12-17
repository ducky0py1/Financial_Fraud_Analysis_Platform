# Analysis queries

Results below come from the generated dataset (500 transactions, seed 42).

## MongoDB aggregations (`mongo/aggregations.py`)

Failed transactions are left out of money totals, since no money actually moved.

| # | Name | Question answered | MongoDB features |
|---|---|---|---|
| 1 | `amount_per_account` | Which accounts send the most money? | `$match`, `$group` (`$sum`, `$avg`), `$sort`, `$round` |
| 2 | `transactions_per_day` | How does activity evolve day by day? | `$dateTrunc` on the BSON date, `$cond`, `$dateToString` |
| 3 | `top_beneficiaries` | Which beneficiaries receive money from the most distinct accounts? | `$addToSet`, `$size` |
| 4 | `most_active_accounts` | Which accounts are the most active, and on how many devices/channels? | `$addToSet`, `$max` |
| 5 | `breakdown` | Distribution by type, status, channel and amount range, in one query | `$facet`, `$sortByCount`, `$bucket` |
| 6 | `night_activity` | Which accounts operate repeatedly between 00:00 and 05:59? | `$hour`, two `$match` stages |

Example results:

1. `amount_per_account`: `ACC043` sent 38,431.39 MAD in 5 operations (it starts an injected R3 chain), then `ACC031` with 31,971.81 MAD.
2. `transactions_per_day`: 30 days, for example 2026-11-01 → 11 transactions, 20,562.64 MAD.
3. `top_beneficiaries`: merchant `BEN522` is paid by 11 distinct accounts. This is normal for a merchant, which is why rule R2 only looks at **transfers within 24 hours**.
4. `most_active_accounts`: `ACC045` → 12 operations, 6 distinct devices (including ATMs), 4 channels.
5. `breakdown`: 212 transfers, 157 payments, 76 withdrawals, 55 deposits; 446 completed, 28 pending, 26 failed.
6. `night_activity`: 28 accounts, for example `ACC074` with 5 night operations.

Run one from Python:

```python
from mongo import aggregations
aggregations.run(db, "top_beneficiaries", limit=5)
```

## Cypher traversals (`graph/queries.py`)

| Name | Question answered | Example (seed 42) |
|---|---|---|
| `account_neighbours` | Which accounts did this account send money to or receive money from? | `ACC031` sent 20,862.34 MAD to `ACC104` (start of an R3 chain) |
| `accounts_sharing_device` | Which other accounts used the same devices as this account? | `ACC116` shares `DEV119` with `ACC117` and `ACC118` (the mule ring) |
| `money_path` | What is the shortest path followed by money between two accounts? | `ACC031 → ACC104 → ACC105 → ACC106` via `TRX0211`, `TRX0212`, `TRX0214` |
| `device_network` | Which accounts used a device, how often and when? | `DEV109`: 5 accounts between 20 and 22 November |

```python
from graph import queries
queries.run(driver, "money_path", from_account="ACC031", to_account="ACC106")
```

The full Cypher text of each query is in `graph/queries.py`. It can be pasted into Neo4j Browser by replacing the `$parameters`.
