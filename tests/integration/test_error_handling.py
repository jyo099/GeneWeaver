"""Integration tests for errors and the research dashboard."""

from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


@pytest.fixture
def client():
    """Create an isolated application test client."""

    settings = Settings(
        _env_file=None,
        app_name="GeneWeaver Test",
        environment="testing",
        database_url="sqlite+aiosqlite:///:memory:",
        alignment_backend="cpu",
        debug=False,
    )

    application = create_app(settings)

    @application.get("/test-unexpected-error")
    async def unexpected_failure():
        raise RuntimeError("private-internal-error-information")

    with TestClient(
        application,
        raise_server_exceptions=False,
    ) as test_client:
        yield test_client


def test_request_id_header(client):
    response = client.get("/health")

    assert response.status_code == 200

    assert UUID(response.headers["X-Request-ID"])


def test_request_ids_are_unique(client):
    first = client.get("/health")
    second = client.get("/health")

    assert first.headers["X-Request-ID"] != second.headers["X-Request-ID"]


def test_unknown_route_returns_standard_error(client):
    response = client.get("/unknown-route")

    assert response.status_code == 404

    body = response.json()

    assert body["success"] is False
    assert body["error"]["code"] == "NOT_FOUND"

    assert body["request_id"] == response.headers["X-Request-ID"]


def test_invalid_uuid_returns_standard_error(client):
    response = client.get("/api/v1/results/invalid-id")

    assert response.status_code == 422

    body = response.json()

    assert body["error"]["code"] == "VALIDATION_ERROR"
    assert body["error"]["details"]["issues"]


def test_validation_does_not_expose_input(client):
    response = client.post(
        "/api/v1/align",
        json={
            "guide_sequence": "PRIVATE-INVALID-SEQUENCE",
            "reference_genome": "test-reference",
            "reference_dataset_version": "v1",
        },
    )

    assert response.status_code == 422

    assert "PRIVATE-INVALID-SEQUENCE" not in response.text


def test_unexpected_error_is_sanitized(client):
    response = client.get("/test-unexpected-error")

    assert response.status_code == 500

    body = response.json()

    assert body["error"]["code"] == "INTERNAL_SERVER_ERROR"

    assert "private-internal-error-information" not in response.text

    assert body["request_id"] == response.headers["X-Request-ID"]


def test_method_not_allowed(client):
    response = client.post("/health")

    assert response.status_code == 405

    assert response.json()["error"]["code"] == "METHOD_NOT_ALLOWED"

    assert "GET" in response.headers["Allow"]


def test_dashboard_loads(client):
    response = client.get("/")

    assert response.status_code == 200
    assert "GeneWeaver" in response.text
    assert "alignment-form" in response.text
    assert "lookup-form" in response.text
    assert "Content-Security-Policy" in response.headers


def test_dashboard_stylesheet_loads(client):
    response = client.get("/static/styles.css")

    assert response.status_code == 200
    assert "text/css" in response.headers["content-type"]


def test_dashboard_javascript_loads(client):
    response = client.get("/static/dashboard.js")

    assert response.status_code == 200
    assert "apiRequest" in response.text


def test_alignment_error_documentation(client):
    response = client.get("/openapi.json")

    assert response.status_code == 200

    schema = response.json()

    responses = schema["paths"]["/api/v1/align"]["post"]["responses"]

    assert "422" in responses
    assert "503" in responses

    assert "ErrorResponse" in schema["components"]["schemas"]
