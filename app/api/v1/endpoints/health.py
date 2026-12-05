"""GeneWeaver application health and readiness endpoints."""

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from app.services.service_health import collect_service_health

router = APIRouter()


@router.get(
    "/health",
    summary="Check application health",
    description="Returns the operational status of GeneWeaver.",
    response_description="Application health information",
)
async def health_check(request: Request) -> dict:
    """Preserve the existing health response."""

    settings = request.app.state.settings

    return {
        "status": "healthy",
        "service": settings.app_name,
        "version": settings.app_version,
    }


@router.get(
    "/health/live",
    summary="Application liveness",
)
async def liveness_check() -> dict:
    """Confirm that the API process can respond."""

    return {
        "status": "alive",
    }


@router.get(
    "/health/ready",
    summary="Infrastructure readiness",
)
async def readiness_check(request: Request) -> JSONResponse:
    """Check database and Redis connectivity."""

    settings = request.app.state.settings

    services = await collect_service_health(
        settings.redis_url,
    )

    ready = all(service["status"] == "available" for service in services.values())

    content = {
        "status": "ready" if ready else "not_ready",
    }

    if settings.environment != "production":
        content["services"] = services

    return JSONResponse(
        status_code=200 if ready else 503,
        content=content,
        headers={"Cache-Control": "no-store"},
    )
