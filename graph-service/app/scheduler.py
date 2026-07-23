"""Periodic Louvain runner."""

from __future__ import annotations

import asyncio

from app.core.config import settings
from app.core.logging import get_logger
from app.services.louvain import LouvainService

logger = get_logger(__name__)


class LouvainScheduler:
    def __init__(self, louvain: LouvainService) -> None:
        self._louvain = louvain
        self._stopped = asyncio.Event()

    async def run(self) -> None:
        logger.info(
            "louvain scheduler started",
            extra={"interval_seconds": settings.louvain_interval_seconds},
        )
        while not self._stopped.is_set():
            try:
                await asyncio.wait_for(
                    self._stopped.wait(),
                    timeout=settings.louvain_interval_seconds,
                )
            except asyncio.TimeoutError:
                pass
            if self._stopped.is_set():
                break
            try:
                await self._louvain.run()
            except Exception:
                logger.error("scheduled louvain run failed", exc_info=True)

    async def stop(self) -> None:
        self._stopped.set()
