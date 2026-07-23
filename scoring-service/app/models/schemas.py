"""Pydantic IO models. Proper OpenAPI response models — no bare dicts."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

TxType = Literal["PAYMENT", "TRANSFER", "CASH_OUT", "CASH_IN", "DEBIT"]


class ScoreRequest(BaseModel):
    """A transaction to score (contract: stream:transactions payload)."""

    transaction_id: str
    timestamp: str | None = None
    step: int | None = None
    type: TxType
    amount: float
    account_id: str
    dest_account_id: str | None = None
    old_balance_orig: float = 0.0
    new_balance_orig: float = 0.0
    old_balance_dest: float = 0.0
    new_balance_dest: float = 0.0
    device_id: str | None = None
    ip_address: str | None = None
    merchant_category: str | None = None
    is_fraud: int = 0

    model_config = {
        "json_schema_extra": {
            "example": {
                "transaction_id": "11111111-1111-1111-1111-111111111111",
                "timestamp": "2026-07-23T12:00:00Z",
                "step": 1,
                "type": "TRANSFER",
                "amount": 181.0,
                "account_id": "C1231006815",
                "dest_account_id": "C1666544295",
                "old_balance_orig": 181.0,
                "new_balance_orig": 0.0,
                "old_balance_dest": 0.0,
                "new_balance_dest": 0.0,
                "device_id": "D789",
                "ip_address": "10.0.0.1",
                "merchant_category": "transfer",
                "is_fraud": 0,
            }
        }
    }


class ScoreResponse(BaseModel):
    transaction_id: str
    fraud_score: float = Field(..., ge=0.0, le=1.0)
    ml_flag: bool


class HealthResponse(BaseModel):
    status: Literal["ok"]
    service: str


class ErrorResponse(BaseModel):
    code: str
    message: str
    correlation_id: str
