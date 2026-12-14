"""Opt-in smoke tests for a running GeneWeaver deployment."""

from __future__ import annotations

import os
import time
from uuid import UUID

import httpx
import pytest

BASE_URL = os.getenv(
    "GW_DEPLOYMENT_TEST_URL",
    "http://127.0.0.1:8000",
)

pytestmark = pytest.mark.skipif(
    os.getenv("GW_RUN_DEPLOYMENT_TESTS") != "1",
    reason="Live deployment tests require explicit activation.",
)


def test_container_dashboard() -> None:
    """Verify that the container serves the dashboard."""

    response = httpx.get(
        f"{BASE_URL}/",
        timeout=10.0,
    )

    assert response.status_code == 200
    assert "GeneWeaver" in response.text


def test_container_health() -> None:
    """Verify that the container health endpoint responds."""

    response = httpx.get(
        f"{BASE_URL}/health",
        timeout=10.0,
    )

    assert response.status_code == 200
    assert isinstance(response.json(), dict)


def test_container_openapi() -> None:
    """Verify that the deployed API exposes its contracts."""

    response = httpx.get(
        f"{BASE_URL}/openapi.json",
        timeout=10.0,
    )

    assert response.status_code == 200

    paths = response.json()["paths"]

    assert "/api/v1/align" in paths
    assert "/api/v1/results/{job_id}" in paths


def test_container_alignment_workflow() -> None:
    """Verify live API, Redis, Celery and PostgreSQL execution."""

    payload = {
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

    with httpx.Client(
        base_url=BASE_URL,
        timeout=10.0,
    ) as client:
        submission = client.post(
            "/api/v1/align",
            json=payload,
        )

        assert submission.status_code == 202, submission.text

        job_id = UUID(submission.json()["job_id"])

        deadline = time.monotonic() + 60

        completed = None

        while time.monotonic() < deadline:
            response = client.get(f"/api/v1/results/{job_id}")

            assert response.status_code == 200, response.text

            body = response.json()

            if body["status"] == "completed":
                completed = body
                break

            if body["status"] in {"failed", "cancelled"}:
                pytest.fail(
                    f"Deployment job {job_id} ended with "
                    f"status {body['status']}: "
                    f"{body.get('error_message')}"
                )

            time.sleep(1)

        assert (
            completed is not None
        ), f"Job {job_id} did not complete within 60 seconds."

        assert completed["progress"] == 100
        assert completed["compute_backend"] == "cpu"
        assert completed["total_results"] > 0

        assert completed["reference_dataset_checksum"]

        for result in completed["results"]:
            assert result["mismatch_count"] == 0
            assert result["score"] == pytest.approx(100.0)

            assert result["target_sequence"] == (payload["guide_sequence"])

            assert result["end_position"] - result["start_position"] == len(
                payload["guide_sequence"]
            )
