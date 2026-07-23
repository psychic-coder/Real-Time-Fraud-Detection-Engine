from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field, field_validator


class TxType(str, Enum):
    PAYMENT = "PAYMENT"
    TRANSFER = "TRANSFER"
    CASH_OUT = "CASH_OUT"
    CASH_IN = "CASH_IN"
    DEBIT = "DEBIT"


class Transaction(BaseModel):
    """Transaction event per the shared contract (simulator -> stream:transactions)."""

    model_config = {"extra": "forbid"}

    transaction_id: str
    timestamp: str  # ISO8601
    step: int = Field(ge=1)
    type: TxType
    amount: float = Field(ge=0)
    account_id: str
    dest_account_id: str
    old_balance_orig: float = Field(ge=0)
    new_balance_orig: float = Field(ge=0)
    old_balance_dest: float = Field(ge=0)
    new_balance_dest: float = Field(ge=0)
    device_id: str
    ip_address: str
    merchant_category: str
    is_fraud: int = Field(ge=0, le=1)  # PaySim label is 0/1, not boolean

    @field_validator("account_id", "dest_account_id", "device_id", "ip_address")
    @classmethod
    def _non_empty(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("identifier fields must be non-empty")
        return v
