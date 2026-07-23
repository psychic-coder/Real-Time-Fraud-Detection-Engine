"""Framework-free, deterministic PaySim-shaped transaction generator.

Distributions below are grounded in the public PaySim v1 dataset (6,362,620 rows).
"""
from __future__ import annotations

import csv
import hashlib
import math
import uuid
from datetime import datetime, timedelta, timezone
from typing import Iterator, Optional

from .models import Transaction, TxType

# PaySim type mix, count/total: CASH_OUT 2,237,500 | PAYMENT 2,151,495 | CASH_IN 1,399,284 | TRANSFER 532,909 | DEBIT 41,432.
_TYPE_WEIGHTS: dict[TxType, float] = {
    TxType.CASH_OUT: 0.3517,
    TxType.PAYMENT: 0.3382,
    TxType.CASH_IN: 0.2200,
    TxType.TRANSFER: 0.0838,
    TxType.DEBIT: 0.0065,
}

# Per-type log-normal (mu, sigma) fit to PaySim per-type means (in comments).
_AMOUNT_LOGNORM: dict[TxType, tuple[float, float]] = {
    TxType.PAYMENT: (8.90, 0.95),  # mean ~= 13,057
    TxType.TRANSFER: (12.60, 1.05),  # mean ~= 910,647
    TxType.CASH_OUT: (11.40, 1.05),  # mean ~= 176,273
    TxType.CASH_IN: (11.35, 1.05),  # mean ~= 168,920
    TxType.DEBIT: (8.10, 0.90),  # mean ~= 5,484
}

# Fraud only in TRANSFER/CASH_OUT. PaySim prevalence: TRANSFER 4,097/532,909 ~=0.77%; CASH_OUT 4,116/2,237,500 ~=0.18%; blended ~0.129%.
_FRAUD_RATE: dict[TxType, float] = {
    TxType.TRANSFER: 0.0077,
    TxType.CASH_OUT: 0.0018,
}

# Synthetic enrichment (not in PaySim); bound deterministically to each destination.
_MERCHANT_CATEGORIES: tuple[str, ...] = (
    "electronics", "groceries", "travel", "gaming", "apparel",
    "digital_goods", "restaurants", "utilities", "crypto", "gift_cards",
)

# Device/IP pools smaller than accounts so reuse manufactures ring/duplicate structure.
_ACCOUNT_POOL = 5000
_DEVICE_POOL = 900
_IP_POOL = 1200

# PaySim spans 744 hourly steps (~30 days).
_EPOCH = datetime(2024, 1, 1, tzinfo=timezone.utc)
_MAX_STEP = 744


class TransactionGenerator:
    def __init__(
        self,
        seed: int = 42,
        csv_path: Optional[str] = None,
        account_pool: int = _ACCOUNT_POOL,
        device_pool: int = _DEVICE_POOL,
        ip_pool: int = _IP_POOL,
    ) -> None:
        import random

        self._seed = seed
        self._rng = random.Random(seed)
        self._csv_path = csv_path
        self._account_pool = account_pool
        self._device_pool = device_pool
        self._ip_pool = ip_pool
        self._count = 0

    # Hash-based so a device/IP/category is stable per account regardless of emission order.
    def _bucket(self, kind: str, key: str, modulus: int) -> int:
        h = hashlib.sha256(f"{self._seed}:{kind}:{key}".encode()).hexdigest()
        return int(h, 16) % modulus

    def _device_for(self, account: str) -> str:
        return f"D{self._bucket('device', account, self._device_pool):04d}"

    def _ip_for(self, account: str) -> str:
        idx = self._bucket("ip", account, self._ip_pool)
        return f"10.{(idx >> 8) & 0xFF}.{(idx >> 4) & 0x0F}.{idx & 0xFF or 1}"

    def _category_for(self, dest: str) -> str:
        return _MERCHANT_CATEGORIES[self._bucket("cat", dest, len(_MERCHANT_CATEGORIES))]

    def _uuid(self) -> str:
        return str(uuid.UUID(int=self._rng.getrandbits(128), version=4))

    def _timestamp(self, step: int) -> str:
        return (_EPOCH + timedelta(hours=step)).isoformat()

    def _synthetic_one(self) -> Transaction:
        rng = self._rng
        types = list(_TYPE_WEIGHTS.keys())
        weights = list(_TYPE_WEIGHTS.values())
        tx_type = rng.choices(types, weights=weights, k=1)[0]

        mu, sigma = _AMOUNT_LOGNORM[tx_type]
        amount = round(math.exp(rng.gauss(mu, sigma)), 2)

        orig_idx = rng.randrange(self._account_pool)
        account_id = f"C{orig_idx:07d}"

        # PaySim: PAYMENT/DEBIT settle to merchants (M...); other types to customers (C...).
        if tx_type in (TxType.PAYMENT, TxType.DEBIT):
            dest_account_id = f"M{rng.randrange(self._account_pool):07d}"
        else:
            dest_account_id = f"C{rng.randrange(self._account_pool):07d}"

        is_fraud = 1 if rng.random() < _FRAUD_RATE.get(tx_type, 0.0) else 0

        old_orig = round(math.exp(rng.gauss(mu + 0.5, sigma)), 2)
        if tx_type == TxType.CASH_IN:
            new_orig = round(old_orig + amount, 2)
        else:
            # PaySim fraud characteristically drains the origin to zero.
            new_orig = 0.0 if is_fraud else round(max(0.0, old_orig - amount), 2)

        old_dest = round(math.exp(rng.gauss(mu + 0.5, sigma)), 2)
        if tx_type == TxType.CASH_IN:
            new_dest = round(max(0.0, old_dest - amount), 2)
        else:
            new_dest = round(old_dest + amount, 2)

        step = 1 + (self._count % _MAX_STEP)
        self._count += 1

        return Transaction(
            transaction_id=self._uuid(),
            timestamp=self._timestamp(step),
            step=step,
            type=tx_type,
            amount=amount,
            account_id=account_id,
            dest_account_id=dest_account_id,
            old_balance_orig=old_orig,
            new_balance_orig=new_orig,
            old_balance_dest=old_dest,
            new_balance_dest=new_dest,
            device_id=self._device_for(account_id),
            ip_address=self._ip_for(account_id),
            merchant_category=self._category_for(dest_account_id),
            is_fraud=is_fraud,
        )

    def _synthetic_stream(self) -> Iterator[Transaction]:
        while True:
            yield self._synthetic_one()

    def _csv_stream(self, path: str) -> Iterator[Transaction]:
        with open(path, newline="") as fh:
            reader = csv.DictReader(fh)
            for row in reader:
                account_id = row["nameOrig"]
                dest_account_id = row["nameDest"]
                step = int(row["step"])
                yield Transaction(
                    transaction_id=self._uuid(),
                    timestamp=self._timestamp(step),
                    step=step,
                    type=TxType(row["type"]),
                    amount=float(row["amount"]),
                    account_id=account_id,
                    dest_account_id=dest_account_id,
                    old_balance_orig=float(row["oldbalanceOrg"]),
                    new_balance_orig=float(row["newbalanceOrig"]),
                    old_balance_dest=float(row["oldbalanceDest"]),
                    new_balance_dest=float(row["newbalanceDest"]),
                    device_id=self._device_for(account_id),
                    ip_address=self._ip_for(account_id),
                    merchant_category=self._category_for(dest_account_id),
                    is_fraud=int(row["isFraud"]),
                )

    def generate(self) -> Iterator[Transaction]:
        """Yield Transactions. CSV source is finite; synthetic is infinite."""
        if self._csv_path:
            import os

            if os.path.isfile(self._csv_path):
                yield from self._csv_stream(self._csv_path)
                return
        yield from self._synthetic_stream()


def to_stream_fields(tx: Transaction) -> dict[str, str]:
    """XADD field map: contract mandates a single `data` field holding the tx JSON."""
    return {"data": tx.model_dump_json()}
