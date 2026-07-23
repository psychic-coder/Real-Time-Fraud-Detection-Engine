from __future__ import annotations

import asyncio
import json
import uuid
from contextlib import asynccontextmanager

import redis.asyncio as aioredis
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.core.config import settings
from app.core.logging import configure_logging, get_logger
from app.consumers.stream_consumer import SimilarityConsumer
from app.db.qdrant_client import QdrantRepo

configure_logging()
logger = get_logger("similarity.api")


class HealthResponse(BaseModel):
    status: str
    service: str


class EnrichmentResponse(BaseModel):
    max_similarity: float
    flag: bool
    neighbor_count: int


class ErrorResponse(BaseModel):
    code: str
    message: str
    correlation_id: str


@asynccontextmanager
async def lifespan(app: FastAPI):
    redis = aioredis.Redis(
        host=settings.redis_host,
        port=settings.redis_port,
        decode_responses=True,
    )
    repo = QdrantRepo()
    await repo.ensure_collection()

    consumer = SimilarityConsumer(redis, repo)
    task = asyncio.create_task(consumer.run())

    app.state.redis = redis
    app.state.repo = repo
    app.state.consumer = consumer
    app.state.consumer_task = task
    logger.info("similarity-service ready")
    try:
        yield
    finally:
        consumer.stop()
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
        await repo.close()
        await redis.aclose()


app = FastAPI(
    title="similarity-service",
    version="1.0.0",
    description=(
        "Fraud-detection similarity enrichment. Consumes stream:transactions, "
        "builds a feature-hash embedding per transaction, upserts to Qdrant, and "
        "flags near-duplicates above the cosine SIMILARITY_THRESHOLD."
    ),
    lifespan=lifespan,
)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    correlation_id = str(uuid.uuid4())
    logger.exception("unhandled error", extra={"correlation_id": correlation_id})
    return JSONResponse(
        status_code=500,
        content=ErrorResponse(
            code="internal_error",
            message="An unexpected error occurred.",
            correlation_id=correlation_id,
        ).model_dump(),
    )


@app.get("/health", response_model=HealthResponse, tags=["ops"])
async def health() -> HealthResponse:
    return HealthResponse(status="ok", service=settings.service_name)


@app.get(
    "/enrich/transaction/{transaction_id}",
    response_model=EnrichmentResponse,
    tags=["enrichment"],
    summary="Similarity enrichment for a transaction",
)
async def enrich_transaction(transaction_id: str, request: Request):
    redis: aioredis.Redis = request.app.state.redis
    raw = await redis.get(f"{settings.key_similarity_tx_prefix}{transaction_id}")
    # Not-yet-computed is a valid no-signal state, not an error (avoids tripping the caller's breaker).
    if raw is None:
        return EnrichmentResponse(max_similarity=0.0, flag=False, neighbor_count=0)
    data = json.loads(raw)
    return EnrichmentResponse(
        max_similarity=data.get("max_similarity", 0.0),
        flag=data.get("flag", False),
        neighbor_count=data.get("neighbor_count", 0),
    )
