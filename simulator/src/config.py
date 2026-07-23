from __future__ import annotations

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Env config; fields map case-insensitively to the contract's UPPER_SNAKE vars."""

    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", case_sensitive=False, extra="ignore"
    )

    redis_host: str = Field(default="localhost")
    redis_port: int = Field(default=6379)
    stream_transactions: str = Field(default="stream:transactions")
    tps: float = Field(default=50.0, gt=0)
    # Blank => grounded synthetic generator; a readable path => real PaySim rows.
    paysim_csv: str | None = Field(default=None)
    sim_seed: int = Field(default=42)
    log_level: str = Field(default="info")


def get_settings() -> Settings:
    return Settings()
