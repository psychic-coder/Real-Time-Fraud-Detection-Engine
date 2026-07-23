from __future__ import annotations

import uuid
from typing import Any

from qdrant_client import AsyncQdrantClient
from qdrant_client.http import models as qmodels

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger("similarity.qdrant")

# Qdrant point ids must be int/UUID, so map transaction_id deterministically.
_POINT_NAMESPACE = uuid.UUID("8f14e45f-ceea-4e5a-9b0a-000000000001")


def point_id_for(transaction_id: str) -> str:
    return str(uuid.uuid5(_POINT_NAMESPACE, transaction_id))


class QdrantRepo:
    def __init__(self) -> None:
        self._client = AsyncQdrantClient(
            host=settings.qdrant_host, port=settings.qdrant_port
        )

    @property
    def client(self) -> AsyncQdrantClient:
        return self._client

    async def ensure_collection(self) -> None:
        exists = await self._client.collection_exists(settings.qdrant_collection)
        if exists:
            return
        await self._client.create_collection(
            collection_name=settings.qdrant_collection,
            vectors_config=qmodels.VectorParams(
                size=settings.qdrant_vector_size,
                distance=qmodels.Distance.COSINE,
            ),
        )
        logger.info("qdrant collection ensured", extra={
            "collection": settings.qdrant_collection,
            "vector_size": settings.qdrant_vector_size,
        })

    async def upsert(
        self, transaction_id: str, vector: list[float], payload: dict[str, Any]
    ) -> None:
        await self._client.upsert(
            collection_name=settings.qdrant_collection,
            points=[
                qmodels.PointStruct(
                    id=point_id_for(transaction_id),
                    vector=vector,
                    payload=payload,
                )
            ],
        )

    async def search(
        self, transaction_id: str, vector: list[float], top_k: int
    ) -> list[dict[str, Any]]:
        self_id = point_id_for(transaction_id)
        # Fetch one extra to compensate for excluding the self-match.
        hits = await self._client.search(
            collection_name=settings.qdrant_collection,
            query_vector=vector,
            limit=top_k + 1,
            with_payload=True,
        )
        results: list[dict[str, Any]] = []
        for hit in hits:
            if str(hit.id) == self_id:
                continue
            payload = hit.payload or {}
            results.append({
                "transaction_id": payload.get("transaction_id"),
                "score": float(hit.score),
            })
            if len(results) >= top_k:
                break
        return results

    async def close(self) -> None:
        await self._client.close()
