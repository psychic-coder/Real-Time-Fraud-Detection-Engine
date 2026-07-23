"""Async Neo4j driver wrapper. All Cypher is parameterized (injection-safe)."""

from __future__ import annotations

from typing import Any

from neo4j import AsyncDriver, AsyncGraphDatabase

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

_GDS_GRAPH_NAME = "accounts-graph"

# Shared-device/IP edges are what turn scattered mule accounts into a ring;
# projection and density edge list use the same set so Louvain and scoring agree.
_UPSERT_TX = """
MERGE (src:Account {id: $account_id})
MERGE (dst:Account {id: $dest_account_id})
MERGE (src)-[:SENT_TO]->(dst)
FOREACH (_ IN CASE WHEN $device_id IS NULL OR $device_id = '' THEN [] ELSE [1] END |
    MERGE (dev:Device {id: $device_id})
    MERGE (src)-[:USED_DEVICE]->(dev))
FOREACH (_ IN CASE WHEN $ip_address IS NULL OR $ip_address = '' THEN [] ELSE [1] END |
    MERGE (ip:IP {addr: $ip_address})
    MERGE (src)-[:USED_IP]->(ip))
"""

_ACCOUNT_EDGES = """
MATCH (a:Account)-[:SENT_TO]->(b:Account)
RETURN a.id AS a, b.id AS b
UNION
MATCH (a:Account)-[:USED_DEVICE]->(:Device)<-[:USED_DEVICE]-(b:Account)
WHERE a.id < b.id
RETURN a.id AS a, b.id AS b
UNION
MATCH (a:Account)-[:USED_IP]->(:IP)<-[:USED_IP]-(b:Account)
WHERE a.id < b.id
RETURN a.id AS a, b.id AS b
"""

_PROJECT_CYPHER = """
CALL gds.graph.project.cypher(
    $graph_name,
    'MATCH (a:Account) RETURN id(a) AS id',
    'MATCH (a:Account)-[:SENT_TO]->(b:Account) RETURN id(a) AS source, id(b) AS target
     UNION
     MATCH (a:Account)-[:USED_DEVICE]->(:Device)<-[:USED_DEVICE]-(b:Account)
     WHERE id(a) < id(b) RETURN id(a) AS source, id(b) AS target
     UNION
     MATCH (a:Account)-[:USED_IP]->(:IP)<-[:USED_IP]-(b:Account)
     WHERE id(a) < id(b) RETURN id(a) AS source, id(b) AS target',
    {validateRelationships: false}
)
YIELD graphName, nodeCount, relationshipCount
RETURN nodeCount, relationshipCount
"""

_LOUVAIN_STREAM = """
CALL gds.louvain.stream($graph_name)
YIELD nodeId, communityId
RETURN gds.util.asNode(nodeId).id AS account_id, communityId AS community_id
"""

_DROP_GRAPH = """
CALL gds.graph.drop($graph_name, false)
YIELD graphName
RETURN graphName
"""

_CLEAR_RINGS = """
MATCH (a:Account)
WHERE a.ring_id IS NOT NULL
REMOVE a.ring_id
"""

_SET_RINGS = """
UNWIND $rows AS row
MATCH (a:Account {id: row.account_id})
SET a.ring_id = row.ring_id
"""


class Neo4jClient:
    def __init__(self) -> None:
        self._driver: AsyncDriver | None = None

    async def connect(self) -> None:
        self._driver = AsyncGraphDatabase.driver(
            settings.neo4j_uri,
            auth=(settings.neo4j_user, settings.neo4j_password),
        )
        await self._driver.verify_connectivity()
        logger.info("neo4j connected", extra={"uri": settings.neo4j_uri})

    async def close(self) -> None:
        if self._driver is not None:
            await self._driver.close()
            self._driver = None

    @property
    def driver(self) -> AsyncDriver:
        if self._driver is None:
            raise RuntimeError("Neo4j driver not connected")
        return self._driver

    async def upsert_transaction(self, tx: dict[str, Any]) -> None:
        params = {
            "account_id": tx["account_id"],
            "dest_account_id": tx.get("dest_account_id") or tx["account_id"],
            "device_id": tx.get("device_id"),
            "ip_address": tx.get("ip_address"),
        }
        async with self.driver.session() as session:
            await session.run(_UPSERT_TX, params)

    async def get_account_edges(self) -> list[tuple[str, str]]:
        async with self.driver.session() as session:
            result = await session.run(_ACCOUNT_EDGES)
            return [(rec["a"], rec["b"]) async for rec in result]

    async def run_louvain(self) -> dict[str, int]:
        """Project the account graph, run GDS Louvain, drop the projection."""
        async with self.driver.session() as session:
            await session.run(_DROP_GRAPH, {"graph_name": _GDS_GRAPH_NAME})
            try:
                await session.run(_PROJECT_CYPHER, {"graph_name": _GDS_GRAPH_NAME})
                result = await session.run(
                    _LOUVAIN_STREAM, {"graph_name": _GDS_GRAPH_NAME}
                )
                assignments = {
                    rec["account_id"]: int(rec["community_id"]) async for rec in result
                }
            finally:
                await session.run(_DROP_GRAPH, {"graph_name": _GDS_GRAPH_NAME})
        return assignments

    async def set_ring_ids(self, rows: list[dict[str, Any]]) -> None:
        async with self.driver.session() as session:
            await session.run(_CLEAR_RINGS)
            if rows:
                await session.run(_SET_RINGS, {"rows": rows})
