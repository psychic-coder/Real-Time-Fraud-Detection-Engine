from __future__ import annotations

import asyncio
import json
import logging
import signal
import sys
from datetime import datetime, timezone

import redis.asyncio as redis

from .config import Settings, get_settings
from .generator import TransactionGenerator, to_stream_fields

SERVICE = "simulator"


class _JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "service": SERVICE,
            "level": record.levelname.lower(),
            "message": record.getMessage(),
        }
        for key in ("transaction_id", "account_id"):
            val = getattr(record, key, None)
            if val is not None:
                payload[key] = val
        return json.dumps(payload)


def _build_logger(level: str) -> logging.Logger:
    logger = logging.getLogger(SERVICE)
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(_JsonFormatter())
    logger.handlers = [handler]
    logger.propagate = False
    return logger


async def run(settings: Settings, logger: logging.Logger, stop: asyncio.Event) -> None:
    client = redis.Redis(host=settings.redis_host, port=settings.redis_port)
    gen = TransactionGenerator(seed=settings.sim_seed, csv_path=settings.paysim_csv)
    interval = 1.0 / settings.tps  # rate limiter: one tx per interval seconds

    source = "csv" if settings.paysim_csv else "synthetic"
    logger.info(f"simulator starting: source={source} tps={settings.tps}")

    try:
        for tx in gen.generate():
            if stop.is_set():
                break
            tx.timestamp = datetime.now(timezone.utc).isoformat()  # real emission time drives pipeline latency
            await client.xadd(settings.stream_transactions, to_stream_fields(tx))
            logger.info(
                "tx emitted",
                extra={"transaction_id": tx.transaction_id, "account_id": tx.account_id},
            )
            try:
                await asyncio.wait_for(stop.wait(), timeout=interval)
                break  # stop signalled during the pacing wait
            except asyncio.TimeoutError:
                pass
    finally:
        await client.aclose()
        logger.info("simulator stopped")


def _install_signal_handlers(loop: asyncio.AbstractEventLoop, stop: asyncio.Event) -> None:
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop.set)
        except NotImplementedError:  # e.g. non-main thread / unsupported platform
            signal.signal(sig, lambda *_: stop.set())


def main() -> None:
    settings = get_settings()
    logger = _build_logger(settings.log_level)
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    stop = asyncio.Event()
    _install_signal_handlers(loop, stop)
    try:
        loop.run_until_complete(run(settings, logger, stop))
    finally:
        loop.close()


if __name__ == "__main__":
    main()
