"""Connectivity diagnostics for GeneWeaver infrastructure."""

from __future__ import annotations

import asyncio
from time import perf_counter

from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.models.database import get_engine

CHECK_TIMEOUT = 2.0


async def check_database() -> dict:
    """Check database connectivity."""

    started = perf_counter()

    async def probe() -> None:
        async with get_engine().connect() as connection:
            await connection.execute(text("SELECT 1"))

    try:
        await asyncio.wait_for(
            probe(),
            timeout=CHECK_TIMEOUT,
        )

        return {
            "status": "available",
            "latency_ms": round(
                (perf_counter() - started) * 1000,
                2,
            ),
        }

    except (SQLAlchemyError, OSError, TimeoutError):
        return {
            "status": "unavailable",
            "latency_ms": None,
        }


async def check_redis(redis_url: str) -> dict:
    """Check Redis connectivity without exposing credentials."""

    started = perf_counter()

    try:
        async with Redis.from_url(
            redis_url,
            socket_connect_timeout=CHECK_TIMEOUT,
            socket_timeout=CHECK_TIMEOUT,
        ) as client:
            available = await asyncio.wait_for(
                client.ping(),
                timeout=CHECK_TIMEOUT,
            )

        return {
            "status": "available" if available else "unavailable",
            "latency_ms": (
                round((perf_counter() - started) * 1000, 2) if available else None
            ),
        }

    except (RedisError, OSError, TimeoutError):
        return {
            "status": "unavailable",
            "latency_ms": None,
        }


async def collect_service_health(redis_url: str) -> dict:
    """Check independent infrastructure services concurrently."""

    database, redis = await asyncio.gather(
        check_database(),
        check_redis(redis_url),
    )

    return {
        "database": database,
        "redis": redis,
    }
