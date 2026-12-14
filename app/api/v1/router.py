"""GeneWeaver API v1 Router."""

from fastapi import APIRouter

from app.api.v1.endpoints import (
    align,
    health,
    references,
    results,
    telemetry,
)

api_router = APIRouter()

api_router.include_router(
    health.router,
    tags=["Health"],
)

api_router.include_router(
    align.router,
    tags=["Alignment"],
)

api_router.include_router(
    results.router,
    tags=["Results"],
)

api_router.include_router(
    telemetry.router,
    tags=["Telemetry"],
)
api_router.include_router(references.router)
