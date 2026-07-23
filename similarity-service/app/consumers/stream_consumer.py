from __future__ import annotations

import asyncio
import json
from typing import Any

import redis.asyncio as aioredis
from redis.exceptions import ResponseError

from app.core.config import settings
from app.core.embedding import embed
from app.core.logging import get_logger
from app.db.qdrant_client import QdrantRepo

logger = get_logger("similarity.consumer")

_CONSUMER_NAME = "similarity-worker"


def compute_result(neighbors: list[dict[str, Any]]) -> dict[str, Any]:
    scores = [n["score"] for n in neighbors if n.get("score") is not None]
    max_similarity = max(scores) if scores else 0.0
    flag = max_similarity >= settings.similarity_threshold
    return {
        "max_similarity": round(max_similarity, 6),
        "neighbor_count": len(neighbors),
        "flag": flag,
        "neighbors": [
            {"transaction_id": n.get("transaction_id"), "score": round(n["score"], 6)}
            for n in neighbors
            if n.get("score") is not None
        ],
    }


def _tx_summary(tx: dict[str, Any]) -> dict[str, Any]:
    return {
        "transaction_id": tx.get("transaction_id"),
        "device_id": tx.get("device_id"),
        "merchant_category": tx.get("merchant_category"),
        "type": tx.get("type"),
        "amount": tx.get("amount"),
        "account_id": tx.get("account_id"),
    }


class SimilarityConsumer:
    def __init__(self, redis: aioredis.Redis, repo: QdrantRepo) -> None:
        self._redis = redis
        self._repo = repo
        self._stop = asyncio.Event()

    async def ensure_group(self) -> None:
        try:
            await self._redis.xgroup_create(
                name=settings.stream_transactions,
                groupname=settings.similarity_consumer_group,
                id="0",
                mkstream=True,
            )
        except ResponseError as exc:
            if "BUSYGROUP" not in str(exc):
                raise

    async def process_tx(self, tx: dict[str, Any]) -> dict[str, Any]:
        transaction_id = tx.get("transaction_id")
        vector = embed(tx, dim=settings.qdrant_vector_size)
        await self._repo.upsert(transaction_id, vector, _tx_summary(tx))
        neighbors = await self._repo.search(
            transaction_id, vector, settings.similarity_top_k
        )
        result = compute_result(neighbors)

        await self._redis.set(
            f"{settings.key_similarity_tx_prefix}{transaction_id}",
            json.dumps(result),
            ex=settings.similarity_tx_ttl_seconds,
        )

        if result["flag"]:
            await self._redis.xadd(
                settings.stream_similarity_flags,
                {"data": json.dumps({
                    "transaction_id": transaction_id,
                    "timestamp": tx.get("timestamp"),
                    "max_similarity": result["max_similarity"],
                    "neighbor_count": result["neighbor_count"],
                    "neighbors": result["neighbors"],
                })},
            )
            logger.info("near-duplicate flagged", extra={
                "transaction_id": transaction_id,
                "max_similarity": result["max_similarity"],
                "neighbor_count": result["neighbor_count"],
            })
        return result

    async def _handle_message(self, msg_id: str, fields: dict[str, Any]) -> None:
        try:
            raw = fields.get("data")
            tx = json.loads(raw) if raw else {}
            if not tx.get("transaction_id"):
                logger.warning("skipping message without transaction_id",
                               extra={"message_id": msg_id})
                return
            await self.process_tx(tx)
        except Exception:  # noqa: BLE001 - never let one bad message kill the loop
            logger.exception("failed processing message",
                             extra={"message_id": msg_id})
        finally:
            await self._redis.xack(
                settings.stream_transactions,
                settings.similarity_consumer_group,
                msg_id,
            )

    async def run(self) -> None:
        await self.ensure_group()
        logger.info("similarity consumer started", extra={
            "stream": settings.stream_transactions,
            "group": settings.similarity_consumer_group,
        })
        while not self._stop.is_set():
            try:
                response = await self._redis.xreadgroup(
                    groupname=settings.similarity_consumer_group,
                    consumername=_CONSUMER_NAME,
                    streams={settings.stream_transactions: ">"},
                    count=32,
                    block=2000,
                )
            except Exception:  # noqa: BLE001 - transient Redis errors: back off
                logger.exception("xreadgroup failed")
                await asyncio.sleep(1)
                continue

            if not response:
                continue
            for _stream, messages in response:
                for msg_id, fields in messages:
                    await self._handle_message(msg_id, fields)

    def stop(self) -> None:
        self._stop.set()
