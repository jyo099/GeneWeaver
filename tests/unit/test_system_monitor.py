"""Tests for hardware monitoring."""

import sys

from app.services.system_monitor import (
    collect_cpu,
    collect_gpu,
    collect_memory,
    collect_system_metrics,
)


def test_cpu_measurements():
    data = collect_cpu()

    assert 0 <= data["utilization_percent"] <= 100


def test_memory_measurements():
    data = collect_memory()

    assert data["total_bytes"] > 0

    assert 0 <= data["available_bytes"] <= data["total_bytes"]

    assert 0 <= data["utilization_percent"] <= 100


def test_gpu_provider_missing(monkeypatch):
    monkeypatch.setitem(
        sys.modules,
        "pynvml",
        None,
    )

    data = collect_gpu()

    assert data["status"] == "unavailable"
    assert data["devices"] == []


def test_system_snapshot(monkeypatch):
    monkeypatch.setitem(
        sys.modules,
        "pynvml",
        None,
    )

    data = collect_system_metrics()

    assert "cpu" in data
    assert "memory" in data
    assert "gpu" in data
    assert data["host_uptime_seconds"] >= 0
