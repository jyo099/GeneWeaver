# GeneWeaver System Monitoring

## Overview

GeneWeaver provides hardware telemetry and infrastructure
connectivity diagnostics through its research dashboard.

## API endpoints

- GET /health
- GET /api/v1/health
- GET /api/v1/health/live
- GET /api/v1/health/ready
- GET /api/v1/telemetry

## Hardware telemetry

CPU and memory measurements are collected using psutil.

Optional NVIDIA GPU telemetry uses NVML through nvidia-ml-py.

Unavailable GPU measurements are represented explicitly.
Missing measurements are never replaced with fabricated values.

## Infrastructure readiness

The readiness endpoint checks database and Redis connectivity.

HTTP 200 indicates successful connectivity checks.

HTTP 503 indicates that one or more required services
could not be reached.

Infrastructure readiness does not guarantee scientific
alignment capability or Celery worker availability.

## Dashboard

The dashboard refreshes telemetry approximately every
five seconds while the browser tab is visible.

The API caches successful snapshots for five seconds
within each API process.

Resource history is maintained in browser memory.

## Security

Detailed telemetry is disabled in production until
authenticated infrastructure access is implemented.

Database credentials and Redis connection strings
are not included in monitoring responses.

## Limitations

- Measurements describe the API host, not remote workers.
- GPU detection does not prove CUDA compute compatibility.
- Intel GPU telemetry is not currently supported.
- Celery worker responsiveness is not yet monitored.
- Historical metrics are not persisted.
- Genome-wide alignment is not yet implemented.

## Validation

Run:

    pytest tests/unit/test_system_monitor.py -v
    pytest tests/integration/test_telemetry_api.py -v
    pytest -q