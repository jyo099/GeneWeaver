"""System telemetry API."""

import asyncio
from datetime import datetime, timezone
from time import monotonic

from fastapi import APIRouter, HTTPException, Request, Response

from app.schemas.telemetry import TelemetryResponse
from app.services.service_health import collect_service_health
from app.services.system_monitor import collect_system_metrics

router = APIRouter()

CACHE_SECONDS = 5.0


@router.get(
    "/telemetry",
    response_model=TelemetryResponse,
    summary="Retrieve system telemetry",
)
async def get_telemetry(
    request: Request,
    response: Response,
) -> TelemetryResponse:
    """Return a short-lived snapshot of system measurements."""

    settings = request.app.state.settings

    if settings.environment == "production":
        raise HTTPException(
            status_code=403,
            detail="Infrastructure telemetry is restricted.",
        )

    response.headers["Cache-Control"] = "no-store"

    state = request.app.state

    if not hasattr(state, "telemetry_lock"):
        state.telemetry_lock = asyncio.Lock()

    async with state.telemetry_lock:
        cached = getattr(state, "telemetry_snapshot", None)
        cached_at = getattr(state, "telemetry_cached_at", 0.0)

        if cached is not None and monotonic() - cached_at < CACHE_SECONDS:
            return cached

        hardware, services = await asyncio.gather(
            asyncio.to_thread(collect_system_metrics),
            collect_service_health(settings.redis_url),
        )

        snapshot = TelemetryResponse(
            collected_at=datetime.now(timezone.utc),
            service=settings.app_name,
            version=settings.app_version,
            configured_backend=settings.alignment_backend,
            services=services,
            **hardware,
        )

        state.telemetry_snapshot = snapshot
        state.telemetry_cached_at = monotonic()

        return snapshot
