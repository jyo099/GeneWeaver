"""End-to-end alignment workflow integration tests."""

from __future__ import annotations

import asyncio
from collections.abc import Iterator
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
)

from app.core.config import Settings
from app.main import create_app
from app.models.alignment import AlignmentJob, AlignmentResult
from app.models.database import Base
from app.services.reference_genome import load_reference
from app.worker.dispatcher import AlignmentDispatchError
from app.worker.processor import (
    AlignmentProcessor,
    LocalReferenceAlignmentProcessor,
)
from app.worker.tasks import (
    create_worker_engine,
    execute_alignment_job,
)


@pytest.fixture
def workflow_environment(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[tuple[TestClient, str, list[UUID]]]:
    """Create an isolated database shared by API and worker."""

    database_path = tmp_path / "alignment_workflow.db"

    database_url = f"sqlite+aiosqlite:///{database_path.as_posix()}"

    async def initialize_schema() -> None:
        engine = create_worker_engine(database_url)

        try:
            async with engine.begin() as connection:
                await connection.run_sync(Base.metadata.create_all)
        finally:
            await engine.dispose()

    asyncio.run(initialize_schema())

    settings = Settings(
        _env_file=None,
        app_name="GeneWeaver Workflow Test",
        environment="testing",
        debug=True,
        database_url=database_url,
        max_sequence_length=1000,
        alignment_backend="cpu",
    )

    dispatched_jobs: list[UUID] = []

    def capture_dispatch(job_id: UUID) -> str:
        dispatched_jobs.append(job_id)
        return str(job_id)

    monkeypatch.setattr(
        "app.api.v1.endpoints.align.enqueue_alignment",
        capture_dispatch,
    )

    application = create_app(settings)

    with TestClient(application) as client:
        yield client, database_url, dispatched_jobs


def valid_payload() -> dict:
    """Return a supported local alignment request."""

    return {
        "guide_sequence": "ATGCGTACGTAGCTAGCTAG",
        "pam_type": "NONE",
        "reference_genome": "sample-reference",
        "reference_dataset_version": "v1",
        "algorithm_name": "geneweaver-baseline",
        "algorithm_version": "0.1.0",
        "compute_backend": "cpu",
        "parameters": {
            "max_mismatches": 0,
        },
    }


def run_worker(
    database_url: str,
    job_id: UUID,
    processor: AlignmentProcessor | None = None,
) -> dict:
    """Execute the real worker lifecycle without a live broker."""

    async def run() -> dict:
        engine = create_worker_engine(database_url)

        factory = async_sessionmaker(
            bind=engine,
            expire_on_commit=False,
            autoflush=False,
        )

        try:
            return await execute_alignment_job(
                job_id=job_id,
                session_factory=factory,
                processor=(
                    processor
                    if processor is not None
                    else LocalReferenceAlignmentProcessor()
                ),
            )
        finally:
            await engine.dispose()

    return asyncio.run(run())


def count_database_records(
    database_url: str,
) -> tuple[int, int]:
    """Count persisted jobs and scientific results."""

    async def run() -> tuple[int, int]:
        engine = create_worker_engine(database_url)

        factory = async_sessionmaker(
            bind=engine,
            expire_on_commit=False,
        )

        try:
            async with factory() as session:
                jobs = await session.scalar(
                    select(func.count()).select_from(AlignmentJob)
                )

                results = await session.scalar(
                    select(func.count()).select_from(AlignmentResult)
                )

                return int(jobs or 0), int(results or 0)

        finally:
            await engine.dispose()

    return asyncio.run(run())


def submit_job(
    client: TestClient,
    payload: dict | None = None,
) -> UUID:
    """Submit a valid job and return its identifier."""

    response = client.post(
        "/api/v1/align",
        json=(payload if payload is not None else valid_payload()),
    )

    assert response.status_code == 202, response.text

    return UUID(response.json()["job_id"])


def retrieve_job(
    client: TestClient,
    job_id: UUID,
) -> dict:
    """Retrieve the persisted job through the real API."""

    response = client.get(f"/api/v1/results/{job_id}")

    assert response.status_code == 200, response.text

    return response.json()


def independent_reference_matches(
    query: str,
    max_mismatches: int,
) -> list[tuple]:
    """Calculate expected matches using plain Python."""

    dataset = load_reference(
        "sample-reference",
        "v1",
        None,
    )

    expected = []

    for record in dataset.records:
        sequence = record.sequence
        window_length = len(query)

        for start in range(len(sequence) - window_length + 1):
            end = start + window_length

            target = sequence[start:end]

            if not set(target).issubset("ACGT"):
                continue

            positions = tuple(
                index
                for index, (left, right) in enumerate(zip(query, target, strict=True))
                if left != right
            )

            if len(positions) <= max_mismatches:
                expected.append(
                    (
                        record.sequence_id,
                        start,
                        end,
                        target,
                        len(positions),
                        positions,
                    )
                )

    return sorted(expected)


def test_complete_alignment_workflow(
    workflow_environment,
) -> None:
    """Verify submission, execution and scientific retrieval."""

    client, database_url, dispatched_jobs = workflow_environment

    job_id = submit_job(client)

    assert dispatched_jobs == [job_id]

    pending = retrieve_job(client, job_id)

    assert pending["status"] == "pending"
    assert pending["progress"] == 0
    assert pending["total_results"] == 0
    assert pending["results"] == []

    execution = run_worker(database_url, job_id)

    assert execution["status"] == "completed"

    completed = retrieve_job(client, job_id)

    assert completed["status"] == "completed"
    assert completed["progress"] == 100
    assert completed["compute_backend"] == "cpu"
    assert completed["algorithm_name"] == ("geneweaver-local-comparison")
    assert completed["started_at"] is not None
    assert completed["completed_at"] is not None
    assert completed["error_message"] is None
    assert completed["results_truncated"] is False

    expected = independent_reference_matches(
        valid_payload()["guide_sequence"],
        0,
    )

    assert expected
    assert completed["total_results"] == len(expected)

    actual = sorted(
        (
            item["chromosome"],
            item["start_position"],
            item["end_position"],
            item["target_sequence"],
            item["mismatch_count"],
            tuple(item["mismatch_positions"]),
        )
        for item in completed["results"]
    )

    assert actual == expected

    for item in completed["results"]:
        assert item["strand"] == "+"
        assert item["pam_sequence"] == "NONE"
        assert item["mismatch_count"] == 0
        assert item["score"] == pytest.approx(100.0)

    assert count_database_records(database_url) == (
        1,
        len(expected),
    )


def test_pending_job_has_no_results(
    workflow_environment,
) -> None:
    """Pending jobs must not expose scientific results."""

    client, database_url, _ = workflow_environment

    job_id = submit_job(client)

    body = retrieve_job(client, job_id)

    assert body["status"] == "pending"
    assert body["progress"] == 0
    assert body["results"] == []
    assert body["total_results"] == 0

    assert count_database_records(database_url) == (1, 0)


def test_duplicate_execution_does_not_duplicate_results(
    workflow_environment,
) -> None:
    """Repeated execution must preserve completed results."""

    client, database_url, _ = workflow_environment

    job_id = submit_job(client)

    first_execution = run_worker(database_url, job_id)

    assert first_execution["status"] == "completed"

    first_result = retrieve_job(client, job_id)

    second_execution = run_worker(database_url, job_id)

    assert second_execution["status"] == "completed"

    second_result = retrieve_job(client, job_id)

    assert first_result == second_result

    assert count_database_records(database_url) == (
        1,
        first_result["total_results"],
    )


def test_unknown_job_returns_404(
    workflow_environment,
) -> None:
    """Unknown identifiers must return HTTP 404."""

    client, _, _ = workflow_environment

    response = client.get(f"/api/v1/results/{uuid4()}")

    assert response.status_code == 404


def test_invalid_job_uuid_returns_422(
    workflow_environment,
) -> None:
    """Malformed identifiers must return HTTP 422."""

    client, _, _ = workflow_environment

    response = client.get("/api/v1/results/invalid-job-uuid")

    assert response.status_code == 422


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("reference_genome", "unknown-reference"),
        ("reference_dataset_version", "unknown-version"),
        ("pam_type", "NGG"),
        ("compute_backend", "gpu"),
        ("parameters", {"max_mismatches": -1}),
        ("parameters", {"max_mismatches": 1000}),
        ("parameters", {"max_mismatches": True}),
        ("parameters", {"unsupported_option": True}),
        ("guide_sequence", "ACGTNNNN"),
    ],
)
def test_invalid_execution_does_not_create_job(
    workflow_environment,
    field: str,
    value,
) -> None:
    """Invalid execution requests must not persist jobs."""

    client, database_url, dispatched_jobs = workflow_environment

    payload = valid_payload()
    payload[field] = value

    response = client.post(
        "/api/v1/align",
        json=payload,
    )

    assert response.status_code == 422

    assert dispatched_jobs == []

    assert count_database_records(database_url) == (0, 0)


def test_reference_checksum_is_persisted(
    workflow_environment,
) -> None:
    """Verify reference dataset provenance."""

    client, database_url, _ = workflow_environment

    dataset = load_reference(
        "sample-reference",
        "v1",
        None,
    )

    job_id = submit_job(client)

    pending = retrieve_job(client, job_id)

    assert pending["reference_dataset_checksum"] == (dataset.checksum)

    run_worker(database_url, job_id)

    completed = retrieve_job(client, job_id)

    assert completed["reference_dataset_checksum"] == (dataset.checksum)


def test_dispatch_failure_is_persisted(
    workflow_environment,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Broker failures must leave a retrievable failed job."""

    client, database_url, _ = workflow_environment

    def failing_dispatch(job_id: UUID) -> str:
        raise AlignmentDispatchError("Simulated broker failure.")

    monkeypatch.setattr(
        "app.api.v1.endpoints.align.enqueue_alignment",
        failing_dispatch,
    )

    response = client.post(
        "/api/v1/align",
        json=valid_payload(),
    )

    assert response.status_code == 503

    details = response.json()["error"]["details"]

    job_id = UUID(details["job_id"])

    failed = retrieve_job(client, job_id)

    assert failed["status"] == "failed"
    assert failed["results"] == []
    assert failed["total_results"] == 0
    assert failed["error_message"] is not None

    assert count_database_records(database_url) == (1, 0)


class FailingProcessor:
    """Simulate a failure after scientific result generation."""

    async def process(
        self,
        job: AlignmentJob,
        session: AsyncSession,
    ) -> None:
        processor = LocalReferenceAlignmentProcessor()

        await processor.process(job, session)

        raise RuntimeError("Simulated scientific processing failure.")


def test_processing_failure_rolls_back_results(
    workflow_environment,
) -> None:
    """Partial scientific results must not survive failure."""

    client, database_url, _ = workflow_environment

    job_id = submit_job(client)

    execution = run_worker(
        database_url,
        job_id,
        processor=FailingProcessor(),
    )

    assert execution["status"] == "failed"

    failed = retrieve_job(client, job_id)

    assert failed["status"] == "failed"
    assert failed["total_results"] == 0
    assert failed["results"] == []
    assert failed["completed_at"] is not None

    assert failed["error_message"] is not None

    assert "Simulated scientific processing failure" not in (failed["error_message"])

    assert count_database_records(database_url) == (1, 0)


def test_multiple_jobs_are_isolated(
    workflow_environment,
) -> None:
    """Independent jobs must not expose each other's results."""

    client, database_url, dispatched_jobs = workflow_environment

    first_id = submit_job(client)
    second_id = submit_job(client)

    assert first_id != second_id
    assert dispatched_jobs == [first_id, second_id]

    run_worker(database_url, first_id)

    first = retrieve_job(client, first_id)
    second = retrieve_job(client, second_id)

    assert first["status"] == "completed"
    assert first["total_results"] > 0

    assert second["status"] == "pending"
    assert second["total_results"] == 0
    assert second["results"] == []

    run_worker(database_url, second_id)

    second = retrieve_job(client, second_id)

    assert second["status"] == "completed"

    assert second["total_results"] == first["total_results"]

    assert count_database_records(database_url) == (
        2,
        first["total_results"] + second["total_results"],
    )


def test_mismatch_results_match_independent_calculation(
    workflow_environment,
) -> None:
    """Validate mismatch results and genomic coordinates."""

    client, database_url, _ = workflow_environment

    payload = valid_payload()

    original = payload["guide_sequence"]

    replacement = "C" if original[0] != "C" else "A"

    query = replacement + original[1:]

    payload["guide_sequence"] = query
    payload["parameters"] = {"max_mismatches": 1}

    job_id = submit_job(client, payload)

    run_worker(database_url, job_id)

    completed = retrieve_job(client, job_id)

    assert completed["status"] == "completed"

    expected = independent_reference_matches(query, 1)

    assert expected
    assert any(item[4] == 1 for item in expected)

    actual = sorted(
        (
            item["chromosome"],
            item["start_position"],
            item["end_position"],
            item["target_sequence"],
            item["mismatch_count"],
            tuple(item["mismatch_positions"]),
        )
        for item in completed["results"]
    )

    assert actual == expected

    for item in completed["results"]:
        assert item["end_position"] - item["start_position"] == len(query)

        expected_score = (1 - item["mismatch_count"] / len(query)) * 100

        assert item["score"] == pytest.approx(expected_score)


def test_automatic_backend_records_actual_cpu_execution(
    workflow_environment,
) -> None:
    """Actual execution backend must be recorded accurately."""

    client, database_url, _ = workflow_environment

    payload = valid_payload()
    payload["compute_backend"] = "auto"

    job_id = submit_job(client, payload)

    pending = retrieve_job(client, job_id)

    assert pending["compute_backend"] == "auto"

    run_worker(database_url, job_id)

    completed = retrieve_job(client, job_id)

    assert completed["status"] == "completed"
    assert completed["compute_backend"] == "cpu"
