"""Integration tests for the alignment submission API."""

from collections.abc import AsyncGenerator
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import Settings
from app.main import create_app
from app.models.database import Base, get_db
from app.worker.dispatcher import AlignmentDispatchError


@pytest.fixture
def test_client():
    """Create an application backed by an isolated SQLite database."""

    settings = Settings(
        _env_file=None,
        app_name="GeneWeaver Test",
        environment="testing",
        debug=True,
        database_url="sqlite+aiosqlite:///:memory:",
        max_sequence_length=1000,
        alignment_backend="cpu",
    )

    application = create_app(settings)

    async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
        engine = create_async_engine("sqlite+aiosqlite:///:memory:")

        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)

        factory = async_sessionmaker(
            engine,
            expire_on_commit=False,
            autoflush=False,
        )

        try:
            async with factory() as session:
                yield session
        finally:
            await engine.dispose()

    application.dependency_overrides[get_db] = override_get_db

    with TestClient(application) as client:
        yield client

    application.dependency_overrides.clear()


def valid_payload() -> dict:
    """Return a valid alignment submission."""

    return {
        "guide_sequence": "ACGTACGTACGTACGTACGT",
        "pam_type": "NGG",
        "reference_genome": "GRCh38",
        "reference_dataset_version": "v1",
        "algorithm_name": "geneweaver-baseline",
        "algorithm_version": "0.1.0",
        "compute_backend": "cpu",
        "parameters": {
            "max_mismatches": 3,
        },
    }


def test_submit_alignment_returns_202(
    test_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Valid requests should be accepted and dispatched."""

    import app.api.v1.endpoints.align as alignment_endpoint

    dispatched_jobs: list[UUID] = []

    def fake_enqueue(job_id: UUID) -> str:
        dispatched_jobs.append(job_id)
        return str(job_id)

    monkeypatch.setattr(
        alignment_endpoint,
        "enqueue_alignment",
        fake_enqueue,
    )

    response = test_client.post(
        "/api/v1/align",
        json=valid_payload(),
    )

    assert response.status_code == 202

    body = response.json()

    assert UUID(body["job_id"])
    assert body["status"] == "pending"
    assert body["message"] == ("Alignment job accepted and queued for processing.")

    assert dispatched_jobs == [UUID(body["job_id"])]


def test_submit_alignment_normalizes_sequence(
    test_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Whitespace and lowercase DNA should be normalized."""

    import app.api.v1.endpoints.align as alignment_endpoint

    monkeypatch.setattr(
        alignment_endpoint,
        "enqueue_alignment",
        lambda job_id: str(job_id),
    )

    payload = valid_payload()
    payload["guide_sequence"] = " acgt acgt acgt acgt acgt "

    response = test_client.post("/api/v1/align", json=payload)

    assert response.status_code == 202


@pytest.mark.parametrize(
    "sequence",
    [
        "",
        "ACGTXYZ",
        "ACGT-ACGT",
        "ACGUACGU",
    ],
)
def test_submit_alignment_rejects_invalid_sequences(
    test_client: TestClient,
    sequence: str,
) -> None:
    """Unsupported DNA symbols should be rejected."""

    payload = valid_payload()
    payload["guide_sequence"] = sequence

    response = test_client.post("/api/v1/align", json=payload)

    assert response.status_code == 422


def test_submit_alignment_rejects_oversized_sequence(
    test_client: TestClient,
) -> None:
    """Sequences exceeding storage limits are rejected."""

    payload = valid_payload()

    payload["guide_sequence"] = "A" * 257

    response = test_client.post(
        "/api/v1/align",
        json=payload,
    )

    assert response.status_code == 422

    body = response.json()

    assert body["error"]["code"] == "VALIDATION_ERROR"

    assert body["error"]["details"]["issues"]


def test_submit_alignment_rejects_missing_required_fields(
    test_client: TestClient,
) -> None:
    """Required reference-genome metadata must be provided."""

    response = test_client.post(
        "/api/v1/align",
        json={
            "guide_sequence": "ACGTACGT",
        },
    )

    assert response.status_code == 422


def test_dispatch_failure_marks_job_failed(
    test_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A broker failure must not leave a job pending."""

    import app.api.v1.endpoints.align as alignment_endpoint

    def failing_enqueue(job_id: UUID) -> str:
        raise AlignmentDispatchError("Redis unavailable.")

    monkeypatch.setattr(
        alignment_endpoint,
        "enqueue_alignment",
        failing_enqueue,
    )

    response = test_client.post(
        "/api/v1/align",
        json=valid_payload(),
    )

    assert response.status_code == 503

    body = response.json()

    assert body["error"]["code"] == "SERVICE_UNAVAILABLE"

    details = body["error"]["details"]

    assert details["status"] == "failed"
    assert UUID(details["job_id"])
