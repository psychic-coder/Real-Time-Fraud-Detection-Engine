"""Async Redis consumer-group loop. Safe as N replicas (shared group + XACK)."""
from __future__ import annotations

import asyncio
import json
import socket
from typing import Any

import redis.asyncio as redis
from redis.exceptions import ResponseError

from app.core.config import Settings
from app.core.features import extract_features
from app.core.logging import get_logger
from app.core.model import OnlineFraudModel

logger = get_logger()


def build_scored_event(tx: dict[str, Any], fraud_score: float, ml_flag: bool) -> dict[str, Any]:
    return {
        "transaction_id": tx.get("transaction_id"),
        "timestamp": tx.get("timestamp"),
        "account_id": tx.get("account_id"),
        "dest_account_id": tx.get("dest_account_id"),
        "type": tx.get("type"),
        "amount": tx.get("amount"),
        "device_id": tx.get("device_id"),
        "fraud_score": round(float(fraud_score), 6),
        "ml_flag": bool(ml_flag),
        "is_fraud": int(tx.get("is_fraud", 0) or 0),
    }


class StreamConsumer:
    def __init__(self, settings: Settings, model: OnlineFraudModel) -> None:
        self._settings = settings
        self._model = model
        self._consumer_name = f"{socket.gethostname()}-{id(self)}"
        self._redis: redis.Redis | None = None
        self._stop = asyncio.Event()

    async def _client(self) -> redis.Redis:
        if self._redis is None:
            self._redis = redis.from_url(
                self._settings.redis_url, decode_responses=True
            )
        return self._redis

    async def ensure_group(self) -> None:
        client = await self._client()
        try:
            await client.xgroup_create(
                name=self._settings.stream_transactions,
                groupname=self._settings.scoring_consumer_group,
                id="0",
                mkstream=True,
            )
        except ResponseError as exc:
            if "BUSYGROUP" not in str(exc):
                raise

    def process(self, tx: dict[str, Any]) -> dict[str, Any]:
        features = extract_features(tx)
        score = self._model.predict_proba_one(features)
        ml_flag = score >= self._settings.ml_review_threshold
        event = build_scored_event(tx, score, ml_flag)
        # Learn after predicting so the tx's own label never leaks into its score.
        self._model.learn_one(features, tx.get("is_fraud", 0))
        return event

    async def _handle_entry(self, client: redis.Redis, entry_id: str, fields: dict[str, str]) -> None:
        try:
            tx = json.loads(fields["data"])
        except (KeyError, json.JSONDecodeError) as exc:
            logger.warning("skipping malformed entry", extra={"entry_id": entry_id, "error": str(exc)})
            await client.xack(
                self._settings.stream_transactions,
                self._settings.scoring_consumer_group,
                entry_id,
            )
            return

        event = self.process(tx)
        await client.xadd(
            self._settings.stream_scored, {"data": json.dumps(event)}
        )
        await client.xack(
            self._settings.stream_transactions,
            self._settings.scoring_consumer_group,
            entry_id,
        )
        logger.info(
            "scored transaction",
            extra={
                "transaction_id": event["transaction_id"],
                "account_id": event["account_id"],
                "fraud_score": event["fraud_score"],
                "ml_flag": event["ml_flag"],
            },
        )

    async def run(self) -> None:
        client = await self._client()
        # Retry so the task survives Redis not being up yet (compose ordering).
        while not self._stop.is_set():
            try:
                await self.ensure_group()
                break
            except Exception as exc:
                logger.error("ensure_group failed, retrying", extra={"error": str(exc)})
                await asyncio.sleep(1.0)
        logger.info(
            "consumer started",
            extra={
                "group": self._settings.scoring_consumer_group,
                "consumer": self._consumer_name,
                "stream": self._settings.stream_transactions,
            },
        )
        while not self._stop.is_set():
            try:
                resp = await client.xreadgroup(
                    groupname=self._settings.scoring_consumer_group,
                    consumername=self._consumer_name,
                    streams={self._settings.stream_transactions: ">"},
                    count=64,
                    block=1000,
                )
            except asyncio.CancelledError:
                break
            except Exception as exc:  # keep the loop alive on transient Redis errors
                logger.error("xreadgroup failed", extra={"error": str(exc)})
                await asyncio.sleep(1.0)
                continue

            if not resp:
                continue
            for _stream, entries in resp:
                for entry_id, fields in entries:
                    await self._handle_entry(client, entry_id, fields)

    async def stop(self) -> None:
        self._stop.set()
        if self._redis is not None:
            await self._redis.aclose()
