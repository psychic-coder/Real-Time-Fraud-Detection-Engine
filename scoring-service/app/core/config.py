"""Env-driven settings (pydantic-settings). Never hardcode hosts/ports/secrets."""
from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    service_name: str = "scoring-service"

    redis_host: str = "redis"
    redis_port: int = 6379

    stream_transactions: str = "stream:transactions"
    stream_scored: str = "stream:scored"

    scoring_port: int = 8001
    scoring_consumer_group: str = "cg-scoring"
    # score >= threshold => flagged for review by the ML model
    ml_review_threshold: float = 0.5

    log_level: str = "info"

    @property
    def redis_url(self) -> str:
        return f"redis://{self.redis_host}:{self.redis_port}"


@lru_cache
def get_settings() -> Settings:
    return Settings()
