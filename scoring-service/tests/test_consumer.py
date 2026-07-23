import asyncio
import json
from unittest.mock import AsyncMock

from app.core.config import Settings
from app.core.model import OnlineFraudModel
from app.consumers.stream_consumer import StreamConsumer, build_scored_event

TX = {
    "transaction_id": "abc-123",
    "timestamp": "2026-07-23T12:00:00Z",
    "account_id": "C1",
    "dest_account_id": "M2",
    "type": "TRANSFER",
    "amount": 1234.56,
    "device_id": "D789",
    "old_balance_orig": 1234.56,
    "new_balance_orig": 0.0,
    "old_balance_dest": 0.0,
    "new_balance_dest": 1234.56,
    "is_fraud": 1,
}

# Exact key set the scored-event contract requires.
_CONTRACT_KEYS = {
    "transaction_id", "timestamp", "account_id", "dest_account_id",
    "type", "amount", "device_id", "fraud_score", "ml_flag", "is_fraud",
}


def test_build_scored_event_matches_contract():
    event = build_scored_event(TX, 0.87, True)
    assert set(event.keys()) == _CONTRACT_KEYS
    assert event["transaction_id"] == "abc-123"
    assert event["account_id"] == "C1"
    assert event["dest_account_id"] == "M2"
    assert event["type"] == "TRANSFER"
    assert event["amount"] == 1234.56
    assert event["device_id"] == "D789"
    assert event["fraud_score"] == 0.87
    assert event["ml_flag"] is True
    assert event["is_fraud"] == 1


def test_handle_entry_xadds_scored_payload_and_acks():
    settings = Settings()
    consumer = StreamConsumer(settings, OnlineFraudModel())

    fake_redis = AsyncMock()

    fields = {"data": json.dumps(TX)}
    asyncio.run(consumer._handle_entry(fake_redis, "1-0", fields))

    fake_redis.xadd.assert_awaited_once()
    stream_arg, payload = fake_redis.xadd.await_args.args
    assert stream_arg == settings.stream_scored
    event = json.loads(payload["data"])
    assert set(event.keys()) == _CONTRACT_KEYS
    assert event["transaction_id"] == "abc-123"
    assert 0.0 <= event["fraud_score"] <= 1.0
    assert isinstance(event["ml_flag"], bool)

    # Entry acknowledged so it is not redelivered to another replica.
    fake_redis.xack.assert_awaited_once_with(
        settings.stream_transactions, settings.scoring_consumer_group, "1-0"
    )


def test_handle_entry_acks_malformed_entry_without_xadd():
    settings = Settings()
    consumer = StreamConsumer(settings, OnlineFraudModel())
    fake_redis = AsyncMock()

    asyncio.run(consumer._handle_entry(fake_redis, "2-0", {"data": "{not json"}))

    fake_redis.xadd.assert_not_awaited()
    fake_redis.xack.assert_awaited_once()
