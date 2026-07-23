"""FastAPI app: /health, POST /score, and a background stream consumer."""
from __future__ import annotations

import asyncio
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.consumers.stream_consumer import StreamConsumer
from app.core.config import get_settings
from app.core.features import extract_features
from app.core.logging import configure_logging, get_logger
from app.core.model import OnlineFraudModel
from app.models.schemas import (
    ErrorResponse,
    HealthResponse,
    ScoreRequest,
    ScoreResponse,
)

settings = get_settings()
configure_logging(settings.log_level)
logger = get_logger()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # One model instance per app (no global mutable module state).
    app.state.model = OnlineFraudModel()
    app.state.consumer = StreamConsumer(settings, app.state.model)
    app.state.consumer_task = asyncio.create_task(app.state.consumer.run())
    logger.info("scoring-service startup complete")
    try:
        yield
    finally:
        await app.state.consumer.stop()
        task = app.state.consumer_task
        task.cancel()
        try:
            await task
        except (asyncio.CancelledError, Exception):
            pass
        logger.info("scoring-service shutdown complete")


app = FastAPI(
    title="Fraud Detection — Scoring Service",
    description="River online-learning fraud scorer. Consumes stream:transactions, "
    "produces stream:scored.",
    version="1.0.0",
    lifespan=lifespan,
)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    correlation_id = str(uuid.uuid4())
    logger.error(
        "unhandled error",
        extra={"correlation_id": correlation_id, "path": str(request.url.path)},
        exc_info=exc,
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
    return HealthResponse(status="ok", service=settings.service_name)


@app.post(
    "/score",
    response_model=ScoreResponse,
    responses={500: {"model": ErrorResponse}},
)
async def score(req: ScoreRequest) -> ScoreResponse:
    """Score one transaction via the online model, then learn from its label."""
    tx = req.model_dump()
    model: OnlineFraudModel = app.state.model
    features = extract_features(tx)
    fraud_score = model.predict_proba_one(features)
    ml_flag = fraud_score >= settings.ml_review_threshold
    model.learn_one(features, tx.get("is_fraud", 0))
    return ScoreResponse(
        transaction_id=req.transaction_id,
        fraud_score=fraud_score,
        ml_flag=ml_flag,
    )
