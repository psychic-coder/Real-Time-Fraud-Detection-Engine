from __future__ import annotations

from app.core.embedding import cosine, embed


def _tx(device: str, merchant: str, ttype: str, amount: float, txid: str = "x") -> dict:
    return {
        "transaction_id": txid,
        "device_id": device,
        "merchant_category": merchant,
        "type": ttype,
        "amount": amount,
    }


def test_embedding_is_deterministic() -> None:
    tx = _tx("D1", "electronics", "PAYMENT", 199.99)
    assert embed(tx) == embed(tx)


def test_embedding_is_normalized() -> None:
    vec = embed(_tx("D1", "electronics", "PAYMENT", 199.99))
    norm = sum(v * v for v in vec) ** 0.5
    assert abs(norm - 1.0) < 1e-9


def test_embedding_respects_requested_dim() -> None:
    assert len(embed(_tx("D1", "electronics", "PAYMENT", 10.0), dim=128)) == 128


def test_ignores_volatile_fields() -> None:
    a = _tx("D1", "electronics", "PAYMENT", 199.99, txid="aaa")
    b = _tx("D1", "electronics", "PAYMENT", 199.99, txid="bbb")
    a["timestamp"] = "2026-01-01T00:00:00Z"
    b["timestamp"] = "2026-07-23T00:00:00Z"
    a["ip_address"] = "10.0.0.1"
    b["ip_address"] = "8.8.8.8"
    assert embed(a) == embed(b)


def test_identical_core_features_high_cosine() -> None:
    a = _tx("D-PHONE", "electronics", "PAYMENT", 199.99)
    b = _tx("D-PHONE", "electronics", "PAYMENT", 200.10)
    assert cosine(embed(a), embed(b)) >= 0.99


def test_different_transactions_low_cosine() -> None:
    a = _tx("D-PHONE", "electronics", "PAYMENT", 199.99)
    b = _tx("D-LAPTOP", "groceries", "TRANSFER", 5432.10)
    assert cosine(embed(a), embed(b)) < 0.5


def test_amount_bucket_separates_magnitudes() -> None:
    same_device = "D-PHONE"
    small = _tx(same_device, "electronics", "PAYMENT", 20.0)
    large = _tx(same_device, "electronics", "PAYMENT", 20000.0)
    assert cosine(embed(small), embed(large)) < 0.92


def test_handles_missing_fields() -> None:
    vec = embed({"transaction_id": "z"})
    assert len(vec) == 64
