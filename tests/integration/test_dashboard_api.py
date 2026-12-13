"""Dashboard and API accessibility integration tests."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


@pytest.fixture
def dashboard_client(
    tmp_path: Path,
) -> Iterator[TestClient]:
    """Create an isolated dashboard application."""

    database_path = tmp_path / "dashboard_test.db"

    settings = Settings(
        _env_file=None,
        app_name="GeneWeaver Dashboard Test",
        environment="testing",
        debug=True,
        database_url=(f"sqlite+aiosqlite:///{database_path.as_posix()}"),
        alignment_backend="cpu",
    )

    application = create_app(settings)

    with TestClient(application) as client:
        yield client


def test_dashboard_is_accessible(
    dashboard_client: TestClient,
) -> None:
    """Verify that the dashboard is served successfully."""

    response = dashboard_client.get("/")

    assert response.status_code == 200

    assert "text/html" in response.headers["content-type"]

    assert "GeneWeaver" in response.text


@pytest.mark.parametrize(
    "section",
    [
        "Overview",
        "New alignment",
        "Job tracking",
        "Alignment results",
        "System monitoring",
    ],
)
def test_dashboard_contains_workspace_sections(
    dashboard_client: TestClient,
    section: str,
) -> None:
    """Verify that essential workspace sections exist."""

    response = dashboard_client.get("/")

    assert response.status_code == 200

    assert section.lower() in response.text.lower()


def test_dashboard_contains_scientific_disclaimer(
    dashboard_client: TestClient,
) -> None:
    """Ensure scientific limitations remain visible."""

    response = dashboard_client.get("/")

    assert response.status_code == 200

    assert "clinical" in response.text.lower()


def test_root_health_endpoint(
    dashboard_client: TestClient,
) -> None:
    """Verify application health accessibility."""

    response = dashboard_client.get("/health")

    assert response.status_code == 200

    assert "application/json" in response.headers["content-type"]

    assert isinstance(response.json(), dict)


def test_versioned_health_endpoint(
    dashboard_client: TestClient,
) -> None:
    """Verify versioned API health accessibility."""

    response = dashboard_client.get("/api/v1/health")

    assert response.status_code == 200

    assert isinstance(response.json(), dict)


def test_swagger_documentation(
    dashboard_client: TestClient,
) -> None:
    """Verify development API documentation."""

    response = dashboard_client.get("/docs")

    assert response.status_code == 200

    assert "swagger" in response.text.lower()


def test_redoc_documentation(
    dashboard_client: TestClient,
) -> None:
    """Verify alternative API documentation."""

    response = dashboard_client.get("/redoc")

    assert response.status_code == 200

    assert "redoc" in response.text.lower()


def test_openapi_alignment_contract(
    dashboard_client: TestClient,
) -> None:
    """Verify alignment routes in the OpenAPI schema."""

    response = dashboard_client.get("/openapi.json")

    assert response.status_code == 200

    schema = response.json()

    paths = schema["paths"]

    assert "/api/v1/align" in paths

    assert "post" in paths["/api/v1/align"]

    assert "/api/v1/results/{job_id}" in paths

    assert "get" in paths["/api/v1/results/{job_id}"]

    submission = paths["/api/v1/align"]["post"]

    assert "202" in submission["responses"]


def test_openapi_results_contract(
    dashboard_client: TestClient,
) -> None:
    """Verify documented result retrieval responses."""

    response = dashboard_client.get("/openapi.json")

    assert response.status_code == 200

    endpoint = response.json()["paths"]["/api/v1/results/{job_id}"]["get"]

    responses = endpoint["responses"]

    assert "200" in responses
    assert "404" in responses
    assert "422" in responses
