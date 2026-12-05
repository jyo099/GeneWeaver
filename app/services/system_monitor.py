"""Real system resource measurements for GeneWeaver."""

from __future__ import annotations

import time

import psutil


def collect_cpu() -> dict:
    """Measure host CPU utilization."""

    return {
        "physical_cores": psutil.cpu_count(logical=False),
        "logical_cores": psutil.cpu_count(logical=True),
        "utilization_percent": psutil.cpu_percent(interval=0.1),
    }


def collect_memory() -> dict:
    """Measure actual host memory usage."""

    memory = psutil.virtual_memory()

    return {
        "total_bytes": memory.total,
        "available_bytes": memory.available,
        "used_bytes": memory.total - memory.available,
        "utilization_percent": memory.percent,
    }


def collect_gpu() -> dict:
    """Collect optional NVIDIA GPU telemetry."""

    try:
        import pynvml
    except ImportError:
        return {
            "status": "unavailable",
            "reason": "NVIDIA telemetry provider is not installed.",
            "devices": [],
        }

    initialized = False

    try:
        pynvml.nvmlInit()
        initialized = True

        devices = []

        for index in range(pynvml.nvmlDeviceGetCount()):
            handle = pynvml.nvmlDeviceGetHandleByIndex(index)

            name = pynvml.nvmlDeviceGetName(handle)

            if isinstance(name, bytes):
                name = name.decode("utf-8", errors="replace")

            memory = pynvml.nvmlDeviceGetMemoryInfo(handle)

            try:
                utilization = pynvml.nvmlDeviceGetUtilizationRates(handle).gpu
            except pynvml.NVMLError:
                utilization = None

            devices.append(
                {
                    "index": index,
                    "name": name,
                    "memory_total_bytes": memory.total,
                    "memory_used_bytes": memory.used,
                    "utilization_percent": utilization,
                }
            )

        return {
            "status": "available" if devices else "unavailable",
            "reason": None if devices else "No NVIDIA devices detected.",
            "devices": devices,
        }

    except pynvml.NVMLError:
        return {
            "status": "unavailable",
            "reason": "NVIDIA telemetry could not be collected.",
            "devices": [],
        }

    finally:
        if initialized:
            try:
                pynvml.nvmlShutdown()
            except pynvml.NVMLError:
                pass


def collect_system_metrics() -> dict:
    """Return a hardware measurement snapshot."""

    return {
        "cpu": collect_cpu(),
        "memory": collect_memory(),
        "gpu": collect_gpu(),
        "host_uptime_seconds": max(
            0,
            int(time.time() - psutil.boot_time()),
        ),
    }
