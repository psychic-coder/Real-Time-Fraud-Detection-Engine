"""Async consumer-group loop: transactions -> Neo4j graph upserts."""

from __future__ import annotations

import asyncio
import json
from typing import Any

from redis.asyncio import Redis
from redis.exceptions import ResponseError

from app.core.config import settings
from app.core.logging import get_logger
from app.db.neo4j_client import Neo4jClient

logger = get_logger(__name__)

_CONSUMER_NAME = "graph-consumer"
_BLOCK_MS = 5000
_BATCH = 50


class StreamConsumer:
    def __init__(self, neo4j: Neo4jClient, redis: Redis) -> None:
        self._neo4j = neo4j
        self._redis = redis
        self._stopped = asyncio.Event()

    async def _ensure_group(self) -> None:
        try:
            await self._redis.xgroup_create(
                settings.stream_transactions,
                settings.graph_consumer_group,
                id="0",
                mkstream=True,
            )
            logger.info(
                "consumer group created",
                extra={"group": settings.graph_consumer_group},
            )
        except ResponseError as exc:
            if "BUSYGROUP" not in str(exc):
                raise

    async def run(self) -> None:
        await self._ensure_group()
        logger.info(
            "graph consumer started",
            extra={"stream": settings.stream_transactions},
        )
        while not self._stopped.is_set():
            try:
                messages = await self._redis.xreadgroup(
                    settings.graph_consumer_group,
                    _CONSUMER_NAME,
                    {settings.stream_transactions: ">"},
                    count=_BATCH,
                    block=_BLOCK_MS,
                )
            except asyncio.CancelledError:
                break
            except Exception:
                logger.warning("xreadgroup failed; retrying", exc_info=True)
                await asyncio.sleep(1)
                continue

            if not messages:
                continue

            for _stream, entries in messages:
                for entry_id, fields in entries:
                    await self._process(entry_id, fields)

    async def _process(self, entry_id: str, fields: dict[str, str]) -> None:
        try:
            tx: dict[str, Any] = json.loads(fields["data"])
            await self._neo4j.upsert_transaction(tx)
            await self._redis.xack(
                settings.stream_transactions,
                settings.graph_consumer_group,
                entry_id,
            )
            logger.info(
                "tx upserted",
                extra={
                    "transaction_id": tx.get("transaction_id"),
                    "account_id": tx.get("account_id"),
                },
            )
        except Exception:
            # Do not ACK: the entry stays pending and is retried on the next read.
            logger.error(
                "tx upsert failed",
                extra={"entry_id": entry_id},
                exc_info=True,
            )

    async def stop(self) -> None:
        self._stopped.set()
