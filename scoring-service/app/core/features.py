"""Pure feature engineering: transaction dict -> River feature dict."""
from __future__ import annotations

from typing import Any

# Fixed set keeps the feature space stable; unseen types yield all-zero one-hots.
TRANSACTION_TYPES = ("PAYMENT", "TRANSFER", "CASH_OUT", "CASH_IN", "DEBIT")

# In PaySim fraud only cashes out via TRANSFER -> CASH_OUT.
_FRAUD_PRONE_TYPES = {"TRANSFER", "CASH_OUT"}


def _num(value: Any) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def extract_features(tx: dict[str, Any]) -> dict[str, float]:
    amount = _num(tx.get("amount"))
    old_orig = _num(tx.get("old_balance_orig"))
    new_orig = _num(tx.get("new_balance_orig"))
    old_dest = _num(tx.get("old_balance_dest"))
    new_dest = _num(tx.get("new_balance_dest"))

    tx_type = str(tx.get("type", "")).upper()

    features: dict[str, float] = {
        "amount": amount,
        # Log dampens the heavy right tail so huge transfers don't dominate.
        "amount_log": _safe_log1p(amount),
        "delta_orig": old_orig - new_orig,
        "delta_dest": new_dest - old_dest,
        # Legit transfers zero out to amount; nonzero residual is a strong fraud signal.
        "error_orig": old_orig - amount - new_orig,
        "error_dest": new_dest - amount - old_dest,
    }

    for t in TRANSACTION_TYPES:
        features[f"type_{t}"] = 1.0 if tx_type == t else 0.0

    features["is_fraud_prone_type"] = 1.0 if tx_type in _FRAUD_PRONE_TYPES else 0.0
    features["orig_emptied"] = 1.0 if old_orig > 0 and new_orig == 0 else 0.0
    features["dest_was_empty"] = 1.0 if old_dest == 0 else 0.0
    features["amount_gt_orig_balance"] = 1.0 if amount > old_orig else 0.0

    return features


def _safe_log1p(x: float) -> float:
    from math import log1p

    return log1p(x) if x > 0 else 0.0
