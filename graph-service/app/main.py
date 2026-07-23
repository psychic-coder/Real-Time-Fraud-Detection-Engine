"""FastAPI app for graph-service: enrichment HTTP + background consumer/scheduler."""

from __future__ import annotations

import asyncio
import json
import uuid
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from redis.asyncio import Redis

from app.consumers.stream_consumer import StreamConsumer
from app.core.config import settings
from app.core.logging import configure_logging, get_logger
from app.db.neo4j_client import Neo4jClient
from app.scheduler import LouvainScheduler
from app.services.louvain import LouvainService

logger = get_logger(__name__)


class HealthResponse(BaseModel):
    status: str = "ok"
    service: str = settings.service_name


class AccountEnrichment(BaseModel):
    ring_id: int | None = Field(None, description="Community id of the flagged ring, null if not in a ring")
    size: int = Field(0, description="Number of accounts in the ring")
    density: float = Field(0.0, description="Intra-community edge density of the ring")
    is_ring: bool = Field(False, description="Whether the account belongs to a flagged ring")


class RingSummary(BaseModel):
    ring_id: int
    account_ids: list[str]
    size: int
    density: float


class DetectResponse(BaseModel):
    correlation_id: str
    ready: bool
    rings: list[RingSummary]


class ErrorResponse(BaseModel):
    code: str
    message: str
    correlation_id: str


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    neo4j = Neo4jClient()
    redis = Redis(
        host=settings.redis_host,
        port=settings.redis_port,
        decode_responses=True,
    )
    try:
        await neo4j.connect()
    except Exception:
        # Don't crash startup while Neo4j boots; background loops retry.
        logger.warning("neo4j not reachable at startup; will retry", exc_info=True)

    louvain = LouvainService(neo4j, redis)
    consumer = StreamConsumer(neo4j, redis)
    scheduler = LouvainScheduler(louvain)

    app.state.neo4j = neo4j
    app.state.redis = redis
    app.state.louvain = louvain

    tasks = [
        asyncio.create_task(consumer.run(), name="stream-consumer"),
        asyncio.create_task(scheduler.run(), name="louvain-scheduler"),
    ]
    logger.info("graph-service started")
    try:
        yield
    finally:
        await consumer.stop()
        await scheduler.stop()
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await neo4j.close()
        await redis.aclose()
        logger.info("graph-service stopped")


app = FastAPI(
    title="graph-service",
    description="Fraud-ring detection via Neo4j + GDS Louvain. Consumes "
    "stream:transactions, flags dense account rings, exposes enrichment.",
    version="1.0.0",
    lifespan=lifespan,
)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    correlation_id = str(uuid.uuid4())
    logger.error(
        "unhandled error",
        extra={"correlation_id": correlation_id, "path": request.url.path},
        exc_info=True,
    )
    return JSONResponse(
        status_code=500,
        content=ErrorResponse(
            code="internal_error",
            message="An unexpected error occurred.",
            correlation_id=correlation_id,
        ).model_dump(),
    )


@app.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    return HealthResponse()


@app.get(
    "/enrich/account/{account_id}",
    response_model=AccountEnrichment,
    responses={500: {"model": ErrorResponse}},
)
async def enrich_account(account_id: str, request: Request) -> AccountEnrichment:
    redis: Redis = request.app.state.redis
    raw = await redis.hget(settings.key_graph_flagged_accounts, account_id)
    if not raw:
        return AccountEnrichment()
    data: dict[str, Any] = json.loads(raw)
    return AccountEnrichment(
        ring_id=data.get("ring_id"),
        size=int(data.get("size", 0)),
        density=float(data.get("density", 0.0)),
        is_ring=True,
    )


@app.post(
    "/detect",
    response_model=DetectResponse,
    responses={500: {"model": ErrorResponse}},
)
async def detect(request: Request) -> DetectResponse:
    louvain: LouvainService = request.app.state.louvain
    result = await louvain.run()
    return DetectResponse(**result)
