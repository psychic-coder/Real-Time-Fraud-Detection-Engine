from __future__ import annotations

import asyncio
import json
from unittest.mock import AsyncMock, patch

import pytest

from src.config import Settings
from src.main import _build_logger, run


class _FakeRedis:
    """Minimal async Redis stand-in — no live server needed."""

    def __init__(self):
        self.adds: list[tuple[str, dict]] = []
        self.aclose = AsyncMock()

    async def xadd(self, stream, fields):
        self.adds.append((stream, fields))
        # Stop the (otherwise infinite) synthetic loop after a few emissions.
        if len(self.adds) >= 5:
            self._stop.set()
        return b"1-0"


@pytest.mark.asyncio
async def test_run_xadds_contract_shaped_payload():
    settings = Settings(
        redis_host="x", redis_port=1, stream_transactions="stream:transactions",
        tps=1000.0, sim_seed=42,
    )
    fake = _FakeRedis()
    stop = asyncio.Event()
    fake._stop = stop
    logger = _build_logger("info")

    with patch("src.main.redis.Redis", return_value=fake):
        await asyncio.wait_for(run(settings, logger, stop), timeout=5)

    assert len(fake.adds) >= 5
    fake.aclose.assert_awaited()
    for stream, fields in fake.adds:
        assert stream == "stream:transactions"
        assert set(fields.keys()) == {"data"}
        decoded = json.loads(fields["data"])
        assert "transaction_id" in decoded and "is_fraud" in decoded


@pytest.mark.asyncio
async def test_run_stops_immediately_when_flag_preset():
    settings = Settings(redis_host="x", redis_port=1, tps=1000.0)
    fake = _FakeRedis()
    stop = asyncio.Event()
    stop.set()  # already asked to stop
    fake._stop = stop
    logger = _build_logger("error")

    with patch("src.main.redis.Redis", return_value=fake):
        await asyncio.wait_for(run(settings, logger, stop), timeout=5)

    assert fake.adds == []
    fake.aclose.assert_awaited()
