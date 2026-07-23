from app.core.features import TRANSACTION_TYPES, extract_features


def test_features_map_known_tx_correctly():
    tx = {
        "type": "TRANSFER",
        "amount": 200.0,
        "old_balance_orig": 200.0,
        "new_balance_orig": 0.0,
        "old_balance_dest": 0.0,
        "new_balance_dest": 200.0,
    }
    f = extract_features(tx)

    assert f["amount"] == 200.0
    assert f["delta_orig"] == 200.0
    assert f["delta_dest"] == 200.0
    # Clean transfer => zero balance-error residuals.
    assert f["error_orig"] == 0.0
    assert f["error_dest"] == 0.0

    assert f["type_TRANSFER"] == 1.0
    assert sum(f[f"type_{t}"] for t in TRANSACTION_TYPES) == 1.0

    assert f["is_fraud_prone_type"] == 1.0
    assert f["orig_emptied"] == 1.0
    assert f["dest_was_empty"] == 1.0
    assert f["amount_gt_orig_balance"] == 0.0


def test_features_handle_missing_and_bad_fields():
    f = extract_features({"type": "PAYMENT", "amount": "not-a-number"})
    assert f["amount"] == 0.0
    assert f["type_PAYMENT"] == 1.0
    assert f["is_fraud_prone_type"] == 0.0
