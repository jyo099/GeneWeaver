"""Database compatibility regression tests for Celery workers."""

from __future__ import annotations

import asyncio
from pathlib import Path
from unittest.mock import patch

from sqlalchemy import text

from app.worker.tasks import create_worker_engine


def test_sqlite_memory_database_connection() -> None:
    """Verify that workers can connect to an in-memory database."""

    async def run() -> None:
        engine = create_worker_engine("sqlite+aiosqlite:///:memory:")

        try:
            async with engine.connect() as connection:
                result = await connection.execute(text("SELECT 1"))

                assert result.scalar_one() == 1

        finally:
            await engine.dispose()

    asyncio.run(run())


def test_sqlite_file_database_connection(
    tmp_path: Path,
) -> None:
    """Verify compatibility with file-based SQLite databases."""

    database_path = tmp_path / "worker_test.db"

    database_url = f"sqlite+aiosqlite:///{database_path.as_posix()}"

    async def run() -> None:
        engine = create_worker_engine(database_url)

        try:
            async with engine.connect() as connection:
                result = await connection.execute(text("SELECT 1"))

                assert result.scalar_one() == 1

        finally:
            await engine.dispose()

    asyncio.run(run())

    assert database_path.exists()


def test_sqlite_transaction_persistence(
    tmp_path: Path,
) -> None:
    """Verify that committed data survives engine disposal."""

    database_path = tmp_path / "persistence_test.db"

    database_url = f"sqlite+aiosqlite:///{database_path.as_posix()}"

    async def run() -> None:
        first_engine = create_worker_engine(database_url)

        try:
            async with first_engine.begin() as connection:
                await connection.execute(
                    text(
                        "CREATE TABLE scientific_test "
                        "(id INTEGER PRIMARY KEY, "
                        "score INTEGER NOT NULL)"
                    )
                )

                await connection.execute(
                    text("INSERT INTO scientific_test " "(id, score) VALUES (1, 100)")
                )

        finally:
            await first_engine.dispose()

        second_engine = create_worker_engine(database_url)

        try:
            async with second_engine.connect() as connection:
                result = await connection.execute(
                    text("SELECT score FROM scientific_test " "WHERE id = 1")
                )

                assert result.scalar_one() == 100

        finally:
            await second_engine.dispose()

    asyncio.run(run())


def test_sqlite_transaction_rollback() -> None:
    """Verify that uncommitted scientific writes are discarded."""

    async def run() -> None:
        engine = create_worker_engine("sqlite+aiosqlite:///:memory:")

        try:
            async with engine.begin() as connection:
                await connection.execute(
                    text("CREATE TABLE scientific_test " "(id INTEGER PRIMARY KEY)")
                )

            async with engine.connect() as connection:
                transaction = await connection.begin()

                await connection.execute(
                    text("INSERT INTO scientific_test " "(id) VALUES (1)")
                )

                await transaction.rollback()

            async with engine.connect() as connection:
                result = await connection.execute(
                    text("SELECT COUNT(*) FROM scientific_test")
                )

                assert result.scalar_one() == 0

        finally:
            await engine.dispose()

    asyncio.run(run())


def test_sqlite_connection_arguments() -> None:
    """Prevent PostgreSQL-only arguments reaching SQLite."""

    with patch("app.worker.tasks.create_async_engine") as mock_create_engine:
        create_worker_engine("sqlite+aiosqlite:///:memory:")

        arguments = mock_create_engine.call_args.kwargs

        assert arguments["connect_args"]["timeout"] == 10

        assert "connect_timeout" not in arguments["connect_args"]

        assert "options" not in arguments["connect_args"]

        assert "pool_size" not in arguments
        assert "max_overflow" not in arguments
        assert "pool_timeout" not in arguments


def test_postgresql_connection_arguments() -> None:
    """Verify PostgreSQL-specific worker configuration."""

    with patch("app.worker.tasks.create_async_engine") as mock_create_engine:
        create_worker_engine("postgresql+psycopg://test:test@localhost/test")

        arguments = mock_create_engine.call_args.kwargs

        assert arguments["pool_size"] == 1

        assert arguments["max_overflow"] == 0

        assert arguments["pool_timeout"] == 5

        assert arguments["pool_pre_ping"] is True

        assert arguments["connect_args"]["connect_timeout"] == 5

        assert "statement_timeout=10000" in arguments["connect_args"]["options"]

        assert "lock_timeout=5000" in arguments["connect_args"]["options"]


def test_database_echo_configuration() -> None:
    """Verify that database logging configuration is preserved."""

    with patch("app.worker.tasks.create_async_engine") as mock_create_engine:
        create_worker_engine(
            "sqlite+aiosqlite:///:memory:",
            database_echo=True,
        )

        arguments = mock_create_engine.call_args.kwargs

        assert arguments["echo"] is True
