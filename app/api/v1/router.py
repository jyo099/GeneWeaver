"""
GeneWeaver API v1 Router.

Centralizes registration of version 1 API endpoints.
"""

from fastapi import APIRouter

from app.api.v1.endpoints import align, health, results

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
