"""Generate a reproducible set of fictitious transactions (default: 500).

Most transactions are ordinary activity. A small number of suspicious
scenarios are injected on purpose so that each detection rule has something
to find:

* R1 shared device      - one personal device used by several accounts;
* R2 common beneficiary - several accounts paying the same beneficiary within hours;
* R3 transfer chain     - money moving A -> B -> C -> D within a few hours.

Every injected scenario is listed in a manifest (scenarios.json), so the
results of the rules can be checked against what was planted.

Usage:  python -m data.generator [--count 500] [--seed 42] [--out data/generated]
"""

from __future__ import annotations

import argparse
import csv
import json
import random
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

from mongo.schema import validate_transaction

# Column order used in the JSON and CSV files.
FIELD_ORDER = (
    "transaction_id", "sender_account", "receiver_account", "beneficiary_id", "device_id",
    "amount", "currency", "timestamp", "transaction_type", "status", "channel", "location",
)

START = datetime(2026, 11, 1)
DAYS = 30

N_ACCOUNTS = 80          # ACC001 .. ACC080  (ordinary customers)
FIRST_MULE_ACCOUNT = 101  # ACC101 .. accounts only used in the injected scenarios
N_MERCHANTS = 25         # BEN501 .. BEN525
ATM_DEVICES = [f"DEV{n}" for n in range(901, 911)]
BRANCH_DEVICES = [f"DEV{n}" for n in range(951, 956)]
CITIES = ["Casablanca", "Rabat", "Marrakech", "Fes", "Tangier", "Agadir", "Oujda", "Kenitra"]


def account_id(n: int) -> str:
    return f"ACC{n:03d}"


def beneficiary_of(account: str) -> str:
    """A person registered as beneficiary shares the number of their account (ACC012 -> BEN012)."""
    return "BEN" + account[3:]


@dataclass
class Generator:
    seed: int = 42
    rng: random.Random = field(init=False)
    transactions: list[dict] = field(default_factory=list)
    scenarios: list[dict] = field(default_factory=list)
    next_device: int = 1
    next_mule: int = FIRST_MULE_ACCOUNT
    scenario_accounts: set = field(default_factory=set)

    def __post_init__(self) -> None:
        self.rng = random.Random(self.seed)
        self.accounts = [account_id(n) for n in range(1, N_ACCOUNTS + 1)]
        # Each customer owns 1 or 2 personal devices that nobody else uses.
        self.devices = {acc: [self._new_device() for _ in range(self.rng.choice([1, 1, 2]))] for acc in self.accounts}
        self.city = {acc: self.rng.choice(CITIES) for acc in self.accounts}
        # Each customer usually sends money to a few regular contacts.
        self.contacts = {
            acc: self.rng.sample([a for a in self.accounts if a != acc], 3) for acc in self.accounts
        }
        self.merchants = [f"BEN{n}" for n in range(501, 501 + N_MERCHANTS)]

    # -- helpers -------------------------------------------------------------
    def _new_device(self) -> str:
        device = f"DEV{self.next_device:03d}"
        self.next_device += 1
        return device

    def _pick(self, k: int) -> list[str]:
        """Pick ordinary accounts not used by another scenario, so scenarios only overlap on purpose."""
        chosen = self.rng.sample([a for a in self.accounts if a not in self.scenario_accounts], k)
        self.scenario_accounts.update(chosen)
        return chosen

    def _new_mule(self) -> str:
        acc = account_id(self.next_mule)
        self.next_mule += 1
        self.city[acc] = self.rng.choice(CITIES)
        return acc

    def _random_time(self, margin_days: int = 0) -> datetime:
        seconds = self.rng.randint(0, (DAYS - margin_days) * 86400 - 1)
        return (START + timedelta(seconds=seconds)).replace(microsecond=0)

    def _add(self, **fields) -> dict:
        doc = {
            "currency": "MAD",
            "status": "completed",
            "location": self.city.get(fields.get("sender_account"), self.rng.choice(CITIES)),
            **fields,
        }
        doc["timestamp"] = doc["timestamp"].replace(microsecond=0)
        self.transactions.append(doc)
        return doc

    def _transfer(self, sender, receiver, device, when, amount, channel="mobile") -> dict:
        return self._add(
            sender_account=sender, receiver_account=receiver, beneficiary_id=beneficiary_of(receiver),
            device_id=device, amount=round(amount, 2), timestamp=when,
            transaction_type="transfer", channel=channel,
        )

    def _record(self, rule: str, description: str, docs: list[dict], **extra) -> None:
        self.scenarios.append({
            "rule": rule, "description": description, "transactions": docs, **extra,
        })

    # -- injected scenarios ------------------------------------------------------
    def inject_shared_devices(self) -> None:
        """R1: one mobile device used by 3, 4 and 5 different accounts within a few days."""
        for size in (3, 4, 5):
            device = self._new_device()
            owners = self._pick(size)
            start = self._random_time(margin_days=7)
            docs = []
            for i, acc in enumerate(owners):
                when = start + timedelta(hours=self.rng.randint(1, 120) + i)
                docs.append(self._transfer(acc, self.rng.choice(self.contacts[acc]), device, when,
                                           self.rng.uniform(800, 6000)))
            self._record("R1", f"Device {device} used by {size} distinct accounts", docs,
                         device_id=device, accounts=owners)

    def inject_common_beneficiaries(self) -> None:
        """R2: 3, 4 and 5 unrelated accounts send money to the same beneficiary within 6 hours."""
        for size in (3, 4, 5):
            receiver = self._new_mule()
            senders = self._pick(size)
            start = self._random_time(margin_days=1)
            docs = []
            for acc in senders:
                when = start + timedelta(minutes=self.rng.randint(5, 360))
                docs.append(self._transfer(acc, receiver, self.rng.choice(self.devices[acc]), when,
                                           self.rng.uniform(2000, 9500)))
            self._record("R2", f"{size} accounts paid beneficiary {beneficiary_of(receiver)} within 6 hours", docs,
                         beneficiary_id=beneficiary_of(receiver), accounts=senders)

    def inject_transfer_chains(self) -> None:
        """R3: chains of 3, 4 and 5 successive transfers within a few hours (layering)."""
        for hops in (3, 4, 5):
            chain = self._pick(1) + [self._new_mule() for _ in range(hops)]
            when = self._random_time(margin_days=1)
            amount = self.rng.uniform(15000, 40000)
            docs = []
            for sender, receiver in zip(chain, chain[1:]):
                device = self.rng.choice(self.devices[sender]) if sender in self.devices else self._new_device()
                docs.append(self._transfer(sender, receiver, device, when, amount, channel="web"))
                when += timedelta(minutes=self.rng.randint(20, 150))
                amount *= self.rng.uniform(0.93, 0.99)  # each mule keeps a small cut
            self._record("R3", f"Chain of {hops} transfers: {' -> '.join(chain)}", docs, accounts=chain)

    def inject_combined_ring(self) -> None:
        """R1 + R3: mule accounts operated from the same device pass money along a chain."""
        device = self._new_device()
        source, destination = self._pick(2)
        mules = [self._new_mule() for _ in range(3)]
        chain = [source] + mules + [destination]
        when = self._random_time(margin_days=1)
        amount = self.rng.uniform(20000, 30000)
        docs = []
        for sender, receiver in zip(chain, chain[1:]):
            used = device if sender in mules else self.rng.choice(self.devices[sender])
            docs.append(self._transfer(sender, receiver, used, when, amount, channel="mobile"))
            when += timedelta(minutes=self.rng.randint(15, 90))
            amount *= 0.97
        self._record("R1+R3", f"Mule ring on device {device}: {' -> '.join(chain)}", docs,
                     device_id=device, accounts=chain)

    # -- ordinary activity ----------------------------------------------------
    def add_normal(self) -> None:
        acc = self.rng.choice(self.accounts)
        kind = self.rng.choices(["transfer", "payment", "withdrawal", "deposit"], weights=[40, 35, 15, 10])[0]
        when = self._random_time()
        status = self.rng.choices(["completed", "pending", "failed"], weights=[90, 6, 4])[0]
        if kind == "transfer":
            doc = self._transfer(acc, self.rng.choice(self.contacts[acc]), self.rng.choice(self.devices[acc]),
                                 when, self.rng.uniform(100, 5000), channel=self.rng.choice(["web", "mobile"]))
        elif kind == "payment":
            doc = self._add(sender_account=acc, beneficiary_id=self.rng.choice(self.merchants),
                            device_id=self.rng.choice(self.devices[acc]), amount=round(self.rng.uniform(20, 2500), 2),
                            timestamp=when, transaction_type="payment", channel=self.rng.choice(["web", "mobile"]))
        else:
            channel = self.rng.choice(["atm", "atm", "branch"])
            device = self.rng.choice(ATM_DEVICES if channel == "atm" else BRANCH_DEVICES)
            doc = self._add(sender_account=acc, device_id=device, amount=float(self.rng.randrange(100, 5001, 100)),
                            timestamp=when, transaction_type=kind, channel=channel)
        doc["status"] = status

    # -- main ------------------------------------------------------------------
    def generate(self, count: int = 500) -> tuple[list[dict], list[dict]]:
        self.inject_shared_devices()
        self.inject_common_beneficiaries()
        self.inject_transfer_chains()
        self.inject_combined_ring()
        if count < len(self.transactions):
            raise ValueError(f"count must be at least {len(self.transactions)}")
        while len(self.transactions) < count:
            self.add_normal()

        # Number the transactions in chronological order: TRX0001, TRX0002, ...
        self.transactions.sort(key=lambda d: d["timestamp"])
        for i, doc in enumerate(self.transactions, start=1):
            doc["transaction_id"] = f"TRX{i:04d}"
        output = [self._serialise(doc) for doc in self.transactions]
        manifest = [
            {**{k: v for k, v in s.items() if k != "transactions"},
             "transaction_ids": [d["transaction_id"] for d in s["transactions"]]}
            for s in self.scenarios
        ]
        return output, manifest

    @staticmethod
    def _serialise(doc: dict) -> dict:
        out = {k: doc.get(k) for k in FIELD_ORDER if doc.get(k) is not None}
        out["timestamp"] = doc["timestamp"].isoformat()
        return out


def generate(count: int = 500, seed: int = 42) -> tuple[list[dict], list[dict]]:
    return Generator(seed=seed).generate(count)


def write_outputs(transactions: list[dict], manifest: list[dict], out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "transactions.json").write_text(json.dumps(transactions, indent=2, ensure_ascii=False), encoding="utf-8")
    with open(out_dir / "transactions.csv", "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(FIELD_ORDER))
        writer.writeheader()
        writer.writerows(transactions)
    (out_dir / "scenarios.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--count", type=int, default=500)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--out", type=Path, default=Path(__file__).parent / "generated")
    args = parser.parse_args()

    transactions, manifest = generate(args.count, args.seed)
    invalid = [t["transaction_id"] for t in transactions if validate_transaction(t)]
    if invalid:
        raise SystemExit(f"Generated invalid transactions: {invalid}")
    write_outputs(transactions, manifest, args.out)
    print(f"{len(transactions)} transactions written to {args.out}")
    for s in manifest:
        print(f"  [{s['rule']}] {s['description']}")


if __name__ == "__main__":
    main()
