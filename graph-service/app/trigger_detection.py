"""CLI: `python -m app.trigger_detection` runs one Louvain pass and prints rings."""

from __future__ import annotations

import asyncio
import json
import uuid

from redis.asyncio import Redis

from app.core.config import settings
from app.core.logging import configure_logging, get_logger
from app.db.neo4j_client import Neo4jClient
from app.services.louvain import LouvainService

logger = get_logger(__name__)


async def _main() -> None:
    configure_logging()
    correlation_id = str(uuid.uuid4())
    neo4j = Neo4jClient()
    redis = Redis(
        host=settings.redis_host,
        port=settings.redis_port,
        decode_responses=True,
    )
    await neo4j.connect()
    try:
        service = LouvainService(neo4j, redis)
        result = await service.run(correlation_id)
    finally:
        await neo4j.close()
        await redis.aclose()

    print(json.dumps(result, indent=2))
    logger.info(
        "manual detection finished",
        extra={"correlation_id": correlation_id, "rings": len(result["rings"])},
    )


if __name__ == "__main__":
    asyncio.run(_main())
