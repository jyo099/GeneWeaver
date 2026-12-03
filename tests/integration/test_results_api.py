"""Integration tests for GeneWeaver results retrieval."""

from collections.abc import AsyncGenerator
from datetime import datetime, timezone
from uuid import UUID, uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import Settings
from app.main import create_app
from app.models.alignment import AlignmentJob, AlignmentResult
from app.models.database import Base, get_db


@pytest.fixture
async def api_environment():
    """Create an isolated database and API client."""

    engine = create_async_engine("sqlite+aiosqlite:///:memory:")

    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    factory = async_sessionmaker(
        engine,
        expire_on_commit=False,
        autoflush=False,
    )

    settings = Settings(
        _env_file=None,
        app_name="GeneWeaver Test",
        environment="testing",
        debug=True,
        database_url="sqlite+aiosqlite:///:memory:",
        alignment_backend="cpu",
    )

    application = create_app(settings)

    async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
        async with factory() as session:
            yield session

    application.dependency_overrides[get_db] = override_get_db

    try:
        transport = ASGITransport(app=application)

        async with AsyncClient(
            transport=transport,
            base_url="http://testserver",
        ) as client:
            yield client, factory

    finally:
        application.dependency_overrides.clear()
        await engine.dispose()


async def create_job(
    factory,
    job_status: str = "pending",
    progress: int = 0,
    error_message: str | None = None,
) -> UUID:
    """Insert an alignment job into the test database."""

    job_id = uuid4()

    job = AlignmentJob(
        id=job_id,
        guide_sequence="ACGTACGTACGTACGTACGT",
        pam_type="NGG",
        reference_genome="test-reference",
        reference_dataset_version="test-v1",
        algorithm_name="geneweaver-baseline",
        algorithm_version="0.1.0",
        compute_backend="cpu",
        parameters={"max_mismatches": 3},
        status=job_status,
        progress=progress,
        error_message=error_message,
    )

    if job_status != "pending":
        job.started_at = datetime.now(timezone.utc)

    if job_status in (
        "completed",
        "failed",
        "cancelled",
    ):
        job.completed_at = datetime.now(timezone.utc)

    async with factory() as session:
        session.add(job)
        await session.commit()

    return job_id


async def create_result(
    factory,
    job_id: UUID,
    start_position: int = 100,
    mismatch_count: int = 0,
) -> UUID:
    """Insert a synthetic test fixture, not a scientific result."""

    result_id = uuid4()

    sequence = "ACGTACGTACGTACGTACGT"

    if mismatch_count == 1:
        sequence = "TCGTACGTACGTACGTACGT"

    result = AlignmentResult(
        id=result_id,
        job_id=job_id,
        chromosome="test-chromosome",
        start_position=start_position,
        end_position=start_position + 20,
        strand="+",
        target_sequence=sequence,
        pam_sequence="AGG",
        mismatch_count=mismatch_count,
        mismatch_positions=([0] if mismatch_count == 1 else []),
        score=None,
        score_components=None,
        result_metadata={
            "source": "synthetic-test-fixture",
        },
    )

    async with factory() as session:
        session.add(result)
        await session.commit()

    return result_id


@pytest.mark.asyncio
async def test_get_pending_job(api_environment):
    """A pending job should return its current status."""

    client, factory = api_environment

    job_id = await create_job(factory)

    response = await client.get(f"/api/v1/results/{job_id}")

    assert response.status_code == 200

    body = response.json()

    assert body["job_id"] == str(job_id)
    assert body["status"] == "pending"
    assert body["progress"] == 0
    assert body["total_results"] == 0
    assert body["results"] == []


@pytest.mark.asyncio
async def test_get_running_job(api_environment):
    """Running jobs should expose persisted progress."""

    client, factory = api_environment

    job_id = await create_job(
        factory,
        job_status="running",
        progress=45,
    )

    response = await client.get(f"/api/v1/results/{job_id}")

    assert response.status_code == 200

    body = response.json()

    assert body["status"] == "running"
    assert body["progress"] == 45
    assert body["started_at"] is not None
    assert body["results"] == []


@pytest.mark.asyncio
async def test_get_completed_job(api_environment):
    """Completed jobs should expose stored results."""

    client, factory = api_environment

    job_id = await create_job(
        factory,
        job_status="completed",
        progress=100,
    )

    result_id = await create_result(
        factory,
        job_id,
    )

    response = await client.get(f"/api/v1/results/{job_id}")

    assert response.status_code == 200

    body = response.json()

    assert body["status"] == "completed"
    assert body["progress"] == 100
    assert body["total_results"] == 1
    assert body["results_truncated"] is False

    result = body["results"][0]

    assert result["id"] == str(result_id)
    assert result["chromosome"] == "test-chromosome"
    assert result["start_position"] == 100
    assert result["end_position"] == 120
    assert result["mismatch_count"] == 0


@pytest.mark.asyncio
async def test_get_failed_job(api_environment):
    """Failed jobs should return a safe error message."""

    client, factory = api_environment

    job_id = await create_job(
        factory,
        job_status="failed",
        error_message="Internal processor failure.",
    )

    response = await client.get(f"/api/v1/results/{job_id}")

    assert response.status_code == 200

    body = response.json()

    assert body["status"] == "failed"
    assert body["error_message"] is not None
    assert "Internal processor failure" not in (body["error_message"])
    assert body["results"] == []


@pytest.mark.asyncio
async def test_get_cancelled_job(api_environment):
    """Cancelled jobs should retain their stored status."""

    client, factory = api_environment

    job_id = await create_job(
        factory,
        job_status="cancelled",
    )

    response = await client.get(f"/api/v1/results/{job_id}")

    assert response.status_code == 200
    assert response.json()["status"] == "cancelled"


@pytest.mark.asyncio
async def test_unknown_job_returns_404(api_environment):
    """Unknown UUIDs should return HTTP 404."""

    client, _ = api_environment

    response = await client.get(f"/api/v1/results/{uuid4()}")

    assert response.status_code == 404

    body = response.json()

    assert body["error"]["code"] == "JOB_NOT_FOUND"

    assert body["error"]["message"] == ("Alignment job not found.")


@pytest.mark.asyncio
async def test_invalid_uuid_returns_422(api_environment):
    """Invalid UUID strings should be rejected."""

    client, _ = api_environment

    response = await client.get("/api/v1/results/invalid-job-id")

    assert response.status_code == 422


@pytest.mark.asyncio
async def test_results_are_isolated_by_job(api_environment):
    """Results from another job must not be included."""

    client, factory = api_environment

    first_job = await create_job(
        factory,
        job_status="completed",
        progress=100,
    )

    second_job = await create_job(
        factory,
        job_status="completed",
        progress=100,
    )

    first_result = await create_result(
        factory,
        first_job,
    )

    await create_result(
        factory,
        second_job,
    )

    response = await client.get(f"/api/v1/results/{first_job}")

    assert response.status_code == 200

    body = response.json()

    assert body["total_results"] == 1
    assert body["results"][0]["id"] == str(first_result)


@pytest.mark.asyncio
async def test_results_ordering(api_environment):
    """Results should be ordered by mismatch count."""

    client, factory = api_environment

    job_id = await create_job(
        factory,
        job_status="completed",
        progress=100,
    )

    await create_result(
        factory,
        job_id,
        start_position=100,
        mismatch_count=1,
    )

    await create_result(
        factory,
        job_id,
        start_position=200,
        mismatch_count=0,
    )

    response = await client.get(f"/api/v1/results/{job_id}")

    assert response.status_code == 200

    results = response.json()["results"]

    assert results[0]["mismatch_count"] == 0
    assert results[1]["mismatch_count"] == 1


@pytest.mark.asyncio
async def test_running_job_hides_partial_results(
    api_environment,
):
    """Unfinished scientific results must not be exposed."""

    client, factory = api_environment

    job_id = await create_job(
        factory,
        job_status="running",
        progress=50,
    )

    await create_result(
        factory,
        job_id,
    )

    response = await client.get(f"/api/v1/results/{job_id}")

    assert response.status_code == 200

    body = response.json()

    assert body["results"] == []
    assert body["total_results"] == 0


@pytest.mark.asyncio
async def test_result_limit(
    api_environment,
    monkeypatch,
):
    """Large result collections should be bounded."""

    import app.api.v1.endpoints.results as endpoint

    monkeypatch.setattr(
        endpoint,
        "MAX_RETURNED_RESULTS",
        1,
    )

    client, factory = api_environment

    job_id = await create_job(
        factory,
        job_status="completed",
        progress=100,
    )

    await create_result(
        factory,
        job_id,
        start_position=100,
    )

    await create_result(
        factory,
        job_id,
        start_position=200,
    )

    response = await client.get(f"/api/v1/results/{job_id}")

    assert response.status_code == 200

    body = response.json()

    assert body["total_results"] == 2
    assert len(body["results"]) == 1
    assert body["results_truncated"] is True
