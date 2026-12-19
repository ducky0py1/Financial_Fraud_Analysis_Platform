# Detection rules

An alert flags a **potentially** suspicious behaviour. It does not prove fraud: a shared device or a common
beneficiary can have a legitimate explanation. Every alert carries a plain-language description of why it was raised.

Default thresholds come from the specification (`rules/base.py`, `RuleSettings`). They can be changed in
`.env` without touching the rule code (see `.env.example`): `R1_MIN_ACCOUNTS`, `R1_WINDOW_DAYS`,
`R2_MIN_SENDERS`, `R2_WINDOW_HOURS`, `R3_MIN_TRANSFERS`, `R3_WINDOW_HOURS`, `R3_MAX_TRANSFERS`. A wrong value
(not a whole number, a minimum below 2, a window below 1) stops the analysis with a clear message. Each analysis
stores the thresholds it used (`analysis_runs.thresholds`), and the PDF report shows them.

## R1: shared device (`rules/r1_shared_device.py`)

| | |
|---|---|
| Data | `Account -[:USED_DEVICE]-> Device`, `Account -[:SENT]-> Transaction -[:VIA_DEVICE]-> Device` |
| Criterion | a **personal** device (web or mobile) used by **≥ 3 distinct accounts within 30 days** |
| Not counted | ATMs and branch terminals (`Device.kind` = `atm` / `branch`), which are shared by nature |
| Statuses | all, including failed attempts (the device was still used) |
| Processing | Cypher selects personal devices with ≥ 3 accounts overall, Python keeps the 30-day windows that reach the threshold |
| Alert content | device, accounts, transactions, time window |
| Positive test | 3 accounts on the same phone within 9 days → 1 alert |
| Negative tests | 1 account only; 5 accounts on an ATM; 3 accounts spread over 40 days → no alert |

## R2: common beneficiary (`rules/r2_common_beneficiary.py`)

| | |
|---|---|
| Data | `Account -[:SENT]-> Transaction -[:TO_BENEFICIARY]-> Beneficiary` |
| Criterion | **≥ 3 distinct accounts** sending a **transfer** to the same beneficiary **within 24 hours** |
| Not counted | failed transfers (no money moved); payments to merchants (many customers paying a shop is normal) |
| Processing | Cypher groups transfers by beneficiary, Python finds the 24-hour windows; overlapping windows form one episode |
| Alert content | beneficiary, sending accounts, transactions, total amount, duration |
| Positive test | 3 accounts pay the same beneficiary within 20 hours → 1 alert listing the 3 transactions |
| Negative tests | 3 transfers 30 hours apart; 3 transfers of which 1 failed; 5 customers paying the same merchant → no alert |

## R3: transfer chain (`rules/r3_transfer_chain.py`)

| | |
|---|---|
| Data | `Account -[:SENT]-> Transaction -[:RECEIVED_BY]-> Account` |
| Criterion | **≥ 3 successive transfers** A → B → C → D, each one **later** than the previous one, the last one **within 24 hours** of the first, without going back to an account already in the chain |
| Not counted | failed transfers |
| Processing | graph traversal with a quantified path pattern (`(...){3,10}`); only the longest chains are kept (a chain of 5 does not also produce its sub-chains) |
| Alert content | full path, transactions, amounts, duration |
| Positive test | A → B → C → D → E within 6 hours → 1 alert with the complete path and its 4 transactions |
| Negative tests | 3 transfers spread over 30 hours; transfers in the wrong time order → no alert |

```cypher
MATCH p = (first:Account)
          ((x:Account)-[:SENT]->(t:Transaction)-[:RECEIVED_BY]->(y:Account)
             WHERE t.transaction_type = 'transfer' AND t.status <> 'failed'){3,10}
          (last:Account)
WHERE all(i IN range(0, size(t) - 2) WHERE t[i].timestamp < t[i + 1].timestamp)
  AND t[size(t) - 1].timestamp <= t[0].timestamp + duration({hours: 24})
RETURN [a IN nodes(p) WHERE a:Account | a.account_id] AS accounts, [tx IN t | tx.transaction_id] AS transactions
```

## Priorities (`rules/priority.py`)

| Situation | Priority |
|---|---|
| R1 or R2 exactly at the threshold (3 accounts) | low |
| R1 or R2 above the threshold | medium |
| R3 chain of 3 transfers | medium |
| R3 chain of 4 transfers or more | high |
| an account or device of the alert is also involved in an alert of another rule | **high** |

A priority ranks the alerts for the analyst. It is not a probability of fraud.

## Analysis runs and repeated alerts (`rules/engine.py`)

`python scripts/run_analysis.py` runs R1, R2 and R3, then:

1. creates an `analysis_runs` document (`RUN001`, …): date, transactions examined, rules executed, number of alerts
   per rule, new and repeated alerts, status (`completed` / `failed`) and errors;
2. stores each detection in `alerts` (`ALT0001`, …) with the `run_id` of the analysis that first found it.

Each alert has a **signature** (for example `R1:DEV109:TRX0012`). When a later analysis finds the same situation,
the existing alert is updated (`last_run_id`, `run_ids`, `times_detected`) instead of being duplicated.
Alerts of earlier analyses therefore stay available.

Ids come from atomic counters (`counters` collection, `findOneAndUpdate` with `$inc`).

## Expected result on the generated dataset (seed 42)

| Rule | Alerts | Matching scenarios in `data/generated/scenarios.json` |
|---|---|---|
| R1 | 4 | `DEV107`, `DEV108`, `DEV109` and the mule ring device `DEV119` |
| R2 | 3 | `BEN101`, `BEN102`, `BEN103` |
| R3 | 4 | the three chains and the mule ring |

Priorities: 4 high, 5 medium and 2 low. The mule ring is high in both R1 and R3, because the same accounts appear in both.
The ring's R3 alert shows one extra hop at the start (`ACC058 → ACC034`): an ordinary transfer to the ring's source
account happened a few hours earlier, so by the rule's definition it belongs to the chain.
