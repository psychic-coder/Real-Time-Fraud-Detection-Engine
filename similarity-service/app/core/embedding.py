"""Deterministic, framework-free feature-hash embedding for transactions.

Features are the fraud-signal-bearing fields only (device_id, merchant_category,
type, log-bucketed amount); volatile fields (transaction_id, timestamp, IP,
balances) are excluded so near-duplicate txns collide to a high cosine score.
"""

from __future__ import annotations

import hashlib
import math
from typing import Any


# Log-scale bucket: cents-level noise collapses to one bucket, order-of-magnitude
# changes separate; width 0.5 in ln-space groups amounts within ~65% of each other.
_AMOUNT_LOG_BUCKET = 0.5


def _amount_bucket(amount: float) -> str:
    try:
        amt = float(amount)
    except (TypeError, ValueError):
        amt = 0.0
    if amt <= 0.0:
        return "amt:0"
    bucket = int(math.log1p(amt) / _AMOUNT_LOG_BUCKET)
    return f"amt:{bucket}"


def _hash_to_dim(token: str, dim: int) -> tuple[int, float]:
    digest = hashlib.sha256(token.encode("utf-8")).digest()
    index = int.from_bytes(digest[:4], "big") % dim
    sign = 1.0 if (digest[4] & 1) == 0 else -1.0
    return index, sign


def _features(tx: dict[str, Any]) -> list[str]:
    device = str(tx.get("device_id", "") or "")
    merchant = str(tx.get("merchant_category", "") or "")
    tx_type = str(tx.get("type", "") or "")
    amount = _amount_bucket(tx.get("amount", 0.0))

    return [
        f"device:{device}",
        f"merchant:{merchant}",
        f"type:{tx_type}",
        amount,
        # Conjunction feature: device+merchant+amount is the core dup fingerprint.
        f"combo:{device}|{merchant}|{amount}",
    ]


def embed(tx: dict[str, Any], dim: int = 64) -> list[float]:
    vec = [0.0] * dim
    for token in _features(tx):
        index, sign = _hash_to_dim(token, dim)
        vec[index] += sign

    norm = math.sqrt(sum(v * v for v in vec))
    if norm == 0.0:
        return vec
    return [v / norm for v in vec]


def cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)
