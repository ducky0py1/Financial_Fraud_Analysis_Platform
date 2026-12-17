# Neo4j graph model

MongoDB stays the source of truth. Neo4j receives a **projection** of each transaction, updated
immediately after every create, update or delete (one-way sync MongoDB → Neo4j).

```mermaid
graph LR
    A1((Account)) -- SENT --> T((Transaction))
    T -- RECEIVED_BY --> A2((Account))
    T -- TO_BENEFICIARY --> B((Beneficiary))
    T -- VIA_DEVICE --> D((Device))
    A1 -. USED_DEVICE .-> D
```

## Nodes

| Label | Key (unique constraint) | Properties |
|---|---|---|
| `Account` | `account_id` | |
| `Device` | `device_id` | |
| `Beneficiary` | `beneficiary_id` | |
| `Transaction` | `transaction_id` | `amount`, `currency`, `timestamp`, `transaction_type`, `status`, `channel`, `location` |

## Relationships and why they exist

| Relationship | Meaning | Justified by |
|---|---|---|
| `(Account)-[:SENT]->(Transaction)` | the account initiated the operation | every rule, traceability back to MongoDB |
| `(Transaction)-[:RECEIVED_BY]->(Account)` | receiving account of a transfer | R3: `Account → Transaction → Account → Transaction …` paths form the transfer chains |
| `(Transaction)-[:TO_BENEFICIARY]->(Beneficiary)` | beneficiary of a transfer or merchant of a payment | R2: several accounts reaching the same beneficiary |
| `(Transaction)-[:VIA_DEVICE]->(Device)` | device used for this operation | R1 with a time window (30 days) |
| `(Account)-[:USED_DEVICE]->(Device)` | shortcut: the account has used this device at least once (`first_seen`, `last_seen`, `count`) | R1: fast lookup of devices shared by several accounts |

### Why transactions are nodes

Putting the transaction itself in the graph (rather than only an `Account → Account` relationship) keeps
each alert traceable to the exact operations that caused it, with their timestamp and amount, which is
needed for explainable rules and for the time windows of R2 and R3.

## Example queries

```cypher
// R1 - devices used by at least 3 distinct accounts
MATCH (a:Account)-[:USED_DEVICE]->(d:Device)
WITH d, collect(DISTINCT a.account_id) AS accounts
WHERE size(accounts) >= 3
RETURN d.device_id, accounts;

// R3 - chains of 3 successive transfers, each later than the previous one, within 24 hours
MATCH p = (a1:Account)-[:SENT]->(t1:Transaction)-[:RECEIVED_BY]->(a2:Account)
          -[:SENT]->(t2:Transaction)-[:RECEIVED_BY]->(a3:Account)
          -[:SENT]->(t3:Transaction)-[:RECEIVED_BY]->(a4:Account)
WHERE t1.timestamp < t2.timestamp < t3.timestamp
  AND duration.between(t1.timestamp, t3.timestamp).hours < 24
RETURN p;
```

## Consistency with MongoDB

| MongoDB field | Neo4j |
|---|---|
| `transaction_id` | `Transaction.transaction_id` |
| `sender_account` | `Account` + `SENT` |
| `receiver_account` | `Account` + `RECEIVED_BY` |
| `beneficiary_id` | `Beneficiary` + `TO_BENEFICIARY` |
| `device_id` | `Device` + `VIA_DEVICE` and `USED_DEVICE` |
| other fields | properties of `Transaction` |
