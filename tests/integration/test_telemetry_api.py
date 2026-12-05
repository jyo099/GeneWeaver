"""Integration tests for monitoring endpoints."""

from unittest.mock import AsyncMock

import pytest
from httpx import ASGITransport, AsyncClient

from app.api.v1.endpoints import health, telemetry
from app.core.config import Settings
from app.main import create_app


@pytest.fixture
def application():
    return create_app(
        Settings(
            _env_file=None,
            environment="testing",
            alignment_backend="cpu",
        )
    )


@pytest.fixture
def available_services():
    return {
        "database": {
            "status": "available",
            "latency_ms": 1.0,
        },
        "redis": {
            "status": "available",
            "latency_ms": 2.0,
        },
    }


@pytest.fixture
def hardware_snapshot():
    # Synthetic values for automated testing only.
    return {
        "cpu": {
            "physical_cores": 4,
            "logical_cores": 8,
            "utilization_percent": 25.0,
        },
        "memory": {
            "total_bytes": 1000,
            "available_bytes": 600,
            "used_bytes": 400,
            "utilization_percent": 40.0,
        },
        "gpu": {
            "status": "unavailable",
            "reason": "Test environment",
            "devices": [],
        },
        "host_uptime_seconds": 100,
    }


async def test_liveness(application):
    async with AsyncClient(
        transport=ASGITransport(app=application),
        base_url="http://test",
    ) as client:
        response = await client.get("/api/v1/health/live")

    assert response.status_code == 200
    assert response.json()["status"] == "alive"


async def test_readiness_available(
    application,
    available_services,
    monkeypatch,
):
    monkeypatch.setattr(
        health,
        "collect_service_health",
        AsyncMock(return_value=available_services),
    )

    async with AsyncClient(
        transport=ASGITransport(app=application),
        base_url="http://test",
    ) as client:
        response = await client.get("/api/v1/health/ready")

    assert response.status_code == 200
    assert response.json()["status"] == "ready"


async def test_readiness_unavailable(
    application,
    available_services,
    monkeypatch,
):
    available_services["redis"] = {
        "status": "unavailable",
        "latency_ms": None,
    }

    monkeypatch.setattr(
        health,
        "collect_service_health",
        AsyncMock(return_value=available_services),
    )

    async with AsyncClient(
        transport=ASGITransport(app=application),
        base_url="http://test",
    ) as client:
        response = await client.get("/api/v1/health/ready")

    assert response.status_code == 503
    assert response.json()["status"] == "not_ready"


async def test_telemetry(
    application,
    hardware_snapshot,
    available_services,
    monkeypatch,
):
    monkeypatch.setattr(
        telemetry,
        "collect_system_metrics",
        lambda: hardware_snapshot,
    )

    monkeypatch.setattr(
        telemetry,
        "collect_service_health",
        AsyncMock(return_value=available_services),
    )

    async with AsyncClient(
        transport=ASGITransport(app=application),
        base_url="http://test",
    ) as client:
        response = await client.get("/api/v1/telemetry")

    assert response.status_code == 200

    data = response.json()

    assert data["cpu"]["utilization_percent"] == 25.0
    assert data["memory"]["utilization_percent"] == 40.0
    assert data["gpu"]["status"] == "unavailable"
    assert data["configured_backend"] == "cpu"

    assert response.headers["Cache-Control"] == "no-store"


async def test_telemetry_cache(
    application,
    hardware_snapshot,
    available_services,
    monkeypatch,
):
    calls = []

    def collect():
        calls.append(True)
        return hardware_snapshot

    monkeypatch.setattr(
        telemetry,
        "collect_system_metrics",
        collect,
    )

    monkeypatch.setattr(
        telemetry,
        "collect_service_health",
        AsyncMock(return_value=available_services),
    )

    async with AsyncClient(
        transport=ASGITransport(app=application),
        base_url="http://test",
    ) as client:
        first = await client.get("/api/v1/telemetry")
        second = await client.get("/api/v1/telemetry")

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json() == second.json()
    assert len(calls) == 1


async def test_production_telemetry_restricted():
    application = create_app(
        Settings(
            _env_file=None,
            environment="production",
        )
    )

    async with AsyncClient(
        transport=ASGITransport(app=application),
        base_url="http://test",
    ) as client:
        response = await client.get("/api/v1/telemetry")

    assert response.status_code == 403
