from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    service_name: str = "graph-service"
    log_level: str = "info"

    # Redis
    redis_host: str = "redis"
    redis_port: int = 6379

    # Streams / keys (shared contract)
    stream_transactions: str = "stream:transactions"
    stream_graph_flags: str = "stream:graph-flags"
    key_graph_flagged_accounts: str = "graph:flagged-accounts"

    # Neo4j
    neo4j_uri: str = "bolt://neo4j:7687"
    neo4j_user: str = "neo4j"
    neo4j_password: str = "fraudpass123"

    # HTTP / consumer
    graph_port: int = 8002
    graph_consumer_group: str = "cg-graph"

    # Louvain / ring detection
    louvain_interval_seconds: int = 30
    ring_min_size: int = 3
    ring_min_density: float = 0.4


settings = Settings()
