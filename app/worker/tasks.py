"""Celery tasks for GeneWeaver alignment processing."""

from __future__ import annotations

import asyncio
import logging
import sys
from datetime import datetime, timezone
from time import perf_counter
from typing import Any
from uuid import UUID

from celery.exceptions import Ignore
from sqlalchemy import select
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import get_settings
from app.models.alignment import AlignmentJob
from app.worker.celery_app import celery_app
from app.worker.processor import (
    AlignmentProcessor,
    get_alignment_processor,
)

logger = logging.getLogger(__name__)


class AlignmentJobNotFoundError(RuntimeError):
    """Raised when a requested alignment job does not exist."""


def utc_now() -> datetime:
    """Return the current timezone-aware UTC timestamp."""

    return datetime.now(timezone.utc)


def create_worker_engine(
    database_url: str,
    database_echo: bool = False,
) -> AsyncEngine:
    """Create a database-aware asynchronous worker engine."""

    url = make_url(database_url)
    backend = url.get_backend_name()

    engine_options: dict[str, Any] = {
        "echo": database_echo,
        "pool_pre_ping": True,
    }

    if backend == "sqlite":
        # SQLite uses timeout instead of connect_timeout.
        engine_options["connect_args"] = {
            "timeout": 10,
        }

    elif backend == "postgresql":
        engine_options.update(
            {
                "pool_size": 1,
                "max_overflow": 0,
                "pool_timeout": 5,
            }
        )

        if url.get_driver_name() == "psycopg":
            engine_options["connect_args"] = {
                "connect_timeout": 5,
                "options": ("-c statement_timeout=10000 " "-c lock_timeout=5000"),
            }

    return create_async_engine(
        database_url,
        **engine_options,
    )


async def execute_alignment_job(
    job_id: UUID,
    session_factory: async_sessionmaker[AsyncSession],
    processor: AlignmentProcessor,
) -> dict[str, Any]:
    """
    Execute an alignment job using an independent database session.

    Job lifecycle:
        pending -> running -> completed / failed
    """

    async with session_factory() as session:
        result = await session.execute(
            select(AlignmentJob).where(AlignmentJob.id == job_id).with_for_update()
        )

        job = result.scalar_one_or_none()

        if job is None:
            raise AlignmentJobNotFoundError(f"Alignment job {job_id} does not exist.")

        # Prevent duplicate execution of non-pending jobs.
        if job.status != "pending":
            return {
                "job_id": str(job_id),
                "status": job.status,
                "message": ("Job was not pending; " "no action was taken."),
            }

        job.status = "running"
        job.progress = 0
        job.started_at = utc_now()
        job.completed_at = None
        job.error_message = None
        job.updated_at = utc_now()

        await session.commit()

    try:
        async with session_factory() as session:
            result = await session.execute(
                select(AlignmentJob).where(AlignmentJob.id == job_id)
            )

            job = result.scalar_one_or_none()

            if job is None:
                raise AlignmentJobNotFoundError(
                    f"Alignment job {job_id} disappeared " "during execution."
                )

            # Execute the configured scientific processor.
            await processor.process(job, session)

            # Persist calculated scientific results.
            await session.flush()

            job.status = "completed"
            job.progress = 100
            job.completed_at = utc_now()
            job.updated_at = utc_now()
            job.error_message = None

            await session.commit()

        return {
            "job_id": str(job_id),
            "status": "completed",
        }

    except Exception as exc:
        logger.exception(
            "Alignment job %s failed during execution.",
            job_id,
        )

        # The previous session rolls back uncommitted results.
        # Record the failure using a separate session.
        async with session_factory() as session:
            result = await session.execute(
                select(AlignmentJob).where(AlignmentJob.id == job_id)
            )

            job = result.scalar_one_or_none()

            if job is not None and job.status == "running":
                job.status = "failed"
                job.error_message = (f"{type(exc).__name__}: {exc}")[:4000]

                job.completed_at = utc_now()
                job.updated_at = utc_now()

                await session.commit()

        return {
            "job_id": str(job_id),
            "status": "failed",
            "error": f"{type(exc).__name__}: {exc}",
        }


@celery_app.task(
    bind=True,
    name="app.worker.tasks.process_alignment_job",
    ignore_result=True,
)
def process_alignment_job(
    self: Any,
    job_id: str,
) -> dict[str, Any]:
    """
    Celery entry point for scientific alignment processing.

    Creates an independent asynchronous database engine
    for each task and disposes it after execution.
    """

    try:
        normalized_job_id = UUID(job_id)

    except (ValueError, TypeError, AttributeError) as exc:
        raise Ignore() from exc

    settings = get_settings()

    async def run() -> dict[str, Any]:
        engine = create_worker_engine(
            database_url=settings.database_url,
            database_echo=settings.database_echo,
        )

        try:
            session_factory = async_sessionmaker(
                bind=engine,
                expire_on_commit=False,
                autoflush=False,
                autocommit=False,
            )

            started = perf_counter()

            logger.info(
                "Starting alignment execution: %s",
                normalized_job_id,
            )

            processor = get_alignment_processor()

            result = await execute_alignment_job(
                job_id=normalized_job_id,
                session_factory=session_factory,
                processor=processor,
            )

            elapsed = perf_counter() - started

            logger.info(
                "Alignment %s finished with status=%s " "in %.3f seconds.",
                normalized_job_id,
                result["status"],
                elapsed,
            )

            return result

        except Exception:
            logger.exception(
                "Alignment execution failed: %s",
                normalized_job_id,
            )
            raise

        finally:
            await engine.dispose()

    # Psycopg asynchronous connections require a selector
    # event loop on Windows.
    database_url = make_url(settings.database_url)

    if (
        sys.platform == "win32"
        and database_url.get_backend_name() == "postgresql"
        and database_url.get_driver_name() == "psycopg"
    ):
        return asyncio.run(
            run(),
            loop_factory=asyncio.SelectorEventLoop,
        )

    return asyncio.run(run())
