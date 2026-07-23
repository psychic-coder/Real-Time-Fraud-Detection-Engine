from __future__ import annotations

import json
from unittest.mock import AsyncMock

import pytest

from app.consumers.stream_consumer import SimilarityConsumer, compute_result
from app.core.config import settings


def test_compute_result_flags_above_threshold() -> None:
    neighbors = [
        {"transaction_id": "a", "score": 0.97},
        {"transaction_id": "b", "score": 0.40},
    ]
    result = compute_result(neighbors)
    assert result["flag"] is True
    assert result["max_similarity"] == 0.97
    assert result["neighbor_count"] == 2


def test_compute_result_no_flag_below_threshold() -> None:
    result = compute_result([{"transaction_id": "a", "score": 0.10}])
    assert result["flag"] is False
    assert result["max_similarity"] == 0.10


def test_compute_result_empty() -> None:
    result = compute_result([])
    assert result == {
        "max_similarity": 0.0,
        "neighbor_count": 0,
        "flag": False,
        "neighbors": [],
    }


@pytest.mark.asyncio
async def test_process_tx_flags_and_writes(monkeypatch) -> None:
    redis = AsyncMock()
    repo = AsyncMock()
    repo.search.return_value = [{"transaction_id": "dup-1", "score": 0.99}]

    consumer = SimilarityConsumer(redis, repo)
    tx = {
        "transaction_id": "tx-123",
        "device_id": "D1",
        "merchant_category": "electronics",
        "type": "PAYMENT",
        "amount": 199.99,
        "timestamp": "2026-07-23T00:00:00Z",
    }
    result = await consumer.process_tx(tx)

    assert result["flag"] is True
    repo.upsert.assert_awaited_once()
    repo.search.assert_awaited_once()

    set_call = redis.set.await_args
    assert set_call.args[0] == f"{settings.key_similarity_tx_prefix}tx-123"
    assert set_call.kwargs["ex"] == settings.similarity_tx_ttl_seconds
    stored = json.loads(set_call.args[1])
    assert stored["flag"] is True

    xadd_call = redis.xadd.await_args
    assert xadd_call.args[0] == settings.stream_similarity_flags
    flag_data = json.loads(xadd_call.args[1]["data"])
    assert flag_data["transaction_id"] == "tx-123"


@pytest.mark.asyncio
async def test_process_tx_no_flag_skips_stream() -> None:
    redis = AsyncMock()
    repo = AsyncMock()
    repo.search.return_value = [{"transaction_id": "other", "score": 0.20}]

    consumer = SimilarityConsumer(redis, repo)
    tx = {
        "transaction_id": "tx-lowsim",
        "device_id": "D1",
        "merchant_category": "electronics",
        "type": "PAYMENT",
        "amount": 199.99,
    }
    result = await consumer.process_tx(tx)

    assert result["flag"] is False
    redis.set.assert_awaited_once()
    redis.xadd.assert_not_awaited()
