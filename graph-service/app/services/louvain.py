"""Louvain community detection + ring flagging orchestration."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any

from redis.asyncio import Redis

from app.core.config import settings
from app.core.logging import get_logger
from app.core.ring_detection import Ring, detect_rings
from app.db.neo4j_client import Neo4jClient

logger = get_logger(__name__)


class LouvainService:
    def __init__(self, neo4j: Neo4jClient, redis: Redis) -> None:
        self._neo4j = neo4j
        self._redis = redis

    async def run(self, correlation_id: str | None = None) -> dict[str, Any]:
        correlation_id = correlation_id or str(uuid.uuid4())
        try:
            assignments = await self._neo4j.run_louvain()
            edges = await self._neo4j.get_account_edges()
        except Exception:
            # Neo4j/GDS not ready: log and let the scheduler retry next interval.
            logger.warning(
                "louvain run skipped: neo4j/gds unavailable",
                extra={"correlation_id": correlation_id},
                exc_info=True,
            )
            return {"correlation_id": correlation_id, "rings": [], "ready": False}

        rings = detect_rings(
            assignments,
            edges,
            min_size=settings.ring_min_size,
            min_density=settings.ring_min_density,
        )

        await self._persist(rings, correlation_id)

        logger.info(
            "louvain run complete",
            extra={
                "correlation_id": correlation_id,
                "accounts": len(assignments),
                "rings": len(rings),
            },
        )
        return {
            "correlation_id": correlation_id,
            "ready": True,
            "rings": [self._ring_dict(r) for r in rings],
        }

    async def _persist(self, rings: list[Ring], correlation_id: str) -> None:
        node_rows: list[dict[str, Any]] = []
        hash_fields: dict[str, str] = {}
        for ring in rings:
            for account_id in ring.account_ids:
                node_rows.append({"account_id": account_id, "ring_id": ring.ring_id})
                hash_fields[account_id] = json.dumps(
                    {"ring_id": ring.ring_id, "size": ring.size, "density": ring.density}
                )

        await self._neo4j.set_ring_ids(node_rows)

        # Overwrite the whole hash each run so accounts that left a ring stop enriching as flagged.
        pipe = self._redis.pipeline()
        pipe.delete(settings.key_graph_flagged_accounts)
        if hash_fields:
            pipe.hset(settings.key_graph_flagged_accounts, mapping=hash_fields)
        await pipe.execute()

        timestamp = datetime.now(timezone.utc).isoformat()
        for ring in rings:
            event = {
                "correlation_id": correlation_id,
                "timestamp": timestamp,
                "ring_id": ring.ring_id,
                "account_ids": list(ring.account_ids),
                "size": ring.size,
                "density": ring.density,
            }
            await self._redis.xadd(
                settings.stream_graph_flags, {"data": json.dumps(event)}
            )

    @staticmethod
    def _ring_dict(ring: Ring) -> dict[str, Any]:
        return {
            "ring_id": ring.ring_id,
            "account_ids": list(ring.account_ids),
            "size": ring.size,
            "density": ring.density,
        }
