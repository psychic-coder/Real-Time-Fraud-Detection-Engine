from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    service_name: str = "similarity-service"

    redis_host: str = "redis"
    redis_port: int = 6379

    stream_transactions: str = "stream:transactions"
    stream_similarity_flags: str = "stream:similarity-flags"

    key_similarity_tx_prefix: str = "similarity:tx:"
    similarity_tx_ttl_seconds: int = 300

    qdrant_host: str = "qdrant"
    qdrant_port: int = 6333
    qdrant_collection: str = "tx_fingerprints"
    qdrant_vector_size: int = 64

    similarity_port: int = 8003
    similarity_consumer_group: str = "cg-similarity"
    # Cosine >= this flags a near-duplicate: tolerates minor field drift while
    # rejecting merely same-category txns.
    similarity_threshold: float = 0.92
    similarity_top_k: int = 5

    log_level: str = "info"


settings = Settings()
