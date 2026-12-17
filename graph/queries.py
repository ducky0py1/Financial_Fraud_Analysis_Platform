"""Cypher exploration queries (graph traversals)."""

from __future__ import annotations

from neo4j import Driver

ACCOUNT_NEIGHBOURS = """
// Accounts that exchanged money with a given account, in both directions
MATCH (a:Account {account_id: $account_id})
MATCH (a)-[:SENT]->(t:Transaction)-[:RECEIVED_BY]->(other:Account)
RETURN other.account_id AS account, 'sent to' AS direction, count(t) AS transfers, sum(t.amount) AS amount
UNION
MATCH (a:Account {account_id: $account_id})
MATCH (other:Account)-[:SENT]->(t:Transaction)-[:RECEIVED_BY]->(a)
RETURN other.account_id AS account, 'received from' AS direction, count(t) AS transfers, sum(t.amount) AS amount
"""

ACCOUNTS_SHARING_DEVICE = """
// Other accounts that used one of the devices of a given account
MATCH (a:Account {account_id: $account_id})-[:USED_DEVICE]->(d:Device)<-[:USED_DEVICE]-(other:Account)
WHERE other <> a
RETURN d.device_id AS device, d.kind AS kind, collect(DISTINCT other.account_id) AS other_accounts
ORDER BY size(other_accounts) DESC
"""

MONEY_PATH = """
// Shortest money path between two accounts (following transfers in their direction)
MATCH (a:Account {account_id: $from_account}), (b:Account {account_id: $to_account})
MATCH p = shortestPath((a)-[:SENT|RECEIVED_BY*..12]->(b))
RETURN [n IN nodes(p) WHERE n:Account | n.account_id] AS accounts,
       [n IN nodes(p) WHERE n:Transaction | n.transaction_id] AS transactions,
       [n IN nodes(p) WHERE n:Transaction | n.amount] AS amounts
"""

DEVICE_NETWORK = """
// Everything around a device: accounts, their transactions and counterparts
MATCH (d:Device {device_id: $device_id})<-[u:USED_DEVICE]-(a:Account)
RETURN a.account_id AS account, u.count AS uses, u.first_seen AS first_seen, u.last_seen AS last_seen
ORDER BY first_seen
"""

QUERIES = {
    "account_neighbours": ACCOUNT_NEIGHBOURS,
    "accounts_sharing_device": ACCOUNTS_SHARING_DEVICE,
    "money_path": MONEY_PATH,
    "device_network": DEVICE_NETWORK,
}


def run(driver: Driver, name: str, database: str = "neo4j", **params) -> list[dict]:
    records, _, _ = driver.execute_query(QUERIES[name], params, database_=database)
    return [r.data() for r in records]
