from __future__ import annotations

import itertools
import json
import os

import pytest

from src.generator import (
    _FRAUD_RATE,
    TransactionGenerator,
    to_stream_fields,
)
from src.models import Transaction, TxType

FIXTURE_CSV = os.path.join(os.path.dirname(__file__), "fixtures", "paysim_sample.csv")


def _take(gen: TransactionGenerator, n: int) -> list[Transaction]:
    return list(itertools.islice(gen.generate(), n))


def test_synthetic_yields_valid_transactions():
    for tx in _take(TransactionGenerator(seed=1), 200):
        assert isinstance(tx, Transaction)
        # Re-validating the dumped payload proves the emitted JSON round-trips.
        Transaction.model_validate_json(tx.model_dump_json())
        assert tx.amount >= 0
        assert tx.is_fraud in (0, 1)
        assert tx.type in set(TxType)


def test_deterministic_for_fixed_seed():
    a = [tx.model_dump() for tx in _take(TransactionGenerator(seed=42), 100)]
    b = [tx.model_dump() for tx in _take(TransactionGenerator(seed=42), 100)]
    assert a == b


def test_different_seed_diverges():
    a = [tx.transaction_id for tx in _take(TransactionGenerator(seed=1), 50)]
    b = [tx.transaction_id for tx in _take(TransactionGenerator(seed=2), 50)]
    assert a != b


def test_stream_field_formatting():
    tx = _take(TransactionGenerator(seed=7), 1)[0]
    fields = to_stream_fields(tx)
    assert set(fields.keys()) == {"data"}
    assert isinstance(fields["data"], str)
    decoded = json.loads(fields["data"])
    assert decoded["transaction_id"] == tx.transaction_id
    assert decoded["is_fraud"] == tx.is_fraud
    assert decoded["type"] == tx.type.value


def test_device_ip_reuse_creates_ring_structure():
    # Fewer devices/IPs than accounts must force reuse across distinct accounts.
    txs = _take(TransactionGenerator(seed=3), 3000)
    devices = {tx.device_id for tx in txs}
    accounts = {tx.account_id for tx in txs}
    assert len(devices) < len(accounts)
    # A given account always maps to the same device/IP (deterministic enrichment).
    seen: dict[str, tuple[str, str]] = {}
    for tx in txs:
        if tx.account_id in seen:
            assert seen[tx.account_id] == (tx.device_id, tx.ip_address)
        seen[tx.account_id] = (tx.device_id, tx.ip_address)


def test_fraud_only_in_transfer_and_cash_out():
    for tx in _take(TransactionGenerator(seed=5), 20000):
        if tx.is_fraud == 1:
            assert tx.type in (TxType.TRANSFER, TxType.CASH_OUT)


def test_fraud_prevalence_matches_paysim():
    n = 60000
    frauds = sum(tx.is_fraud for tx in _take(TransactionGenerator(seed=11), n))
    rate = frauds / n
    # PaySim overall fraud base rate ~= 0.0013. Wide tolerance to stay robust to RNG.
    assert 0.0006 < rate < 0.0025, rate


def test_type_mix_roughly_matches_paysim():
    n = 40000
    counts: dict[TxType, int] = {t: 0 for t in TxType}
    for tx in _take(TransactionGenerator(seed=9), n):
        counts[tx.type] += 1
    # PAYMENT+CASH_OUT dominate (~69%); DEBIT is rare (~0.65%).
    assert counts[TxType.DEBIT] / n < 0.02
    assert (counts[TxType.CASH_OUT] + counts[TxType.PAYMENT]) / n > 0.6


def test_csv_source_maps_columns():
    txs = _take(TransactionGenerator(seed=1, csv_path=FIXTURE_CSV), 100)
    assert len(txs) == 6  # finite: exactly the fixture rows
    first = txs[0]
    assert first.type == TxType.PAYMENT
    assert first.amount == 9839.64
    assert first.account_id == "C1231006815"
    assert first.dest_account_id == "M1979787155"
    # Row 2 is a labelled fraud TRANSFER in the fixture.
    assert txs[1].type == TxType.TRANSFER and txs[1].is_fraud == 1


def test_missing_csv_falls_back_to_synthetic():
    gen = TransactionGenerator(seed=1, csv_path="/nonexistent/paysim.csv")
    txs = _take(gen, 10)  # synthetic is infinite; islice bounds it
    assert len(txs) == 10


def test_fraud_rate_constants_are_paysim_grounded():
    # Guard the documented per-type prevalence against accidental edits.
    assert _FRAUD_RATE[TxType.TRANSFER] == pytest.approx(0.0077)
    assert _FRAUD_RATE[TxType.CASH_OUT] == pytest.approx(0.0018)
