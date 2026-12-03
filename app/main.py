"""GeneWeaver main application."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from html import escape
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from app.api.v1.endpoints.health import health_check
from app.api.v1.router import api_router
from app.core.config import Settings, get_settings
from app.core.error_handlers import register_exception_handlers
from app.middleware.request_id import RequestIDMiddleware
from app.models.database import (
    close_database,
    initialize_database,
)

logger = logging.getLogger("geneweaver")

WEB_DIRECTORY = Path(__file__).resolve().parent / "web"


def create_app(
    settings: Settings | None = None,
) -> FastAPI:
    """Create the GeneWeaver application."""

    app_settings = settings or get_settings()

    is_production = app_settings.environment == "production"

    @asynccontextmanager
    async def lifespan(
        application: FastAPI,
    ) -> AsyncIterator[None]:
        """Manage application startup and shutdown."""

        logger.info("=" * 60)
        logger.info("GENEWEAVER SERVER STARTING")
        logger.info(
            "Application: %s",
            app_settings.app_name,
        )
        logger.info(
            "Version: %s",
            app_settings.app_version,
        )
        logger.info(
            "Environment: %s",
            app_settings.environment,
        )

        await initialize_database(
            database_url=app_settings.database_url,
            echo=app_settings.database_echo,
        )

        try:
            logger.info("Database initialized successfully.")

            logger.info("Dashboard: http://127.0.0.1:8000/")

            logger.info(
                "Health: http://127.0.0.1:8000%s/health",
                app_settings.api_prefix,
            )

            logger.info(
                "Alignment: POST %s/align",
                app_settings.api_prefix,
            )

            logger.info(
                "Results: GET %s/results/{job_id}",
                app_settings.api_prefix,
            )

            if not is_production:
                logger.info("Swagger: http://127.0.0.1:8000/docs")

            logger.info("=" * 60)

            yield

        finally:
            await close_database()
            logger.info("Database resources released.")

    application = FastAPI(
        title=app_settings.app_name,
        description=(
            "GPU-Accelerated CRISPR-Cas9 Alignment Engine "
            "for genomic sequence analysis and off-target screening."
        ),
        version=app_settings.app_version,
        docs_url=None if is_production else "/docs",
        redoc_url=None if is_production else "/redoc",
        openapi_url=None if is_production else "/openapi.json",
        lifespan=lifespan,
        debug=False,
    )

    application.state.settings = app_settings

    register_exception_handlers(application)

    application.add_middleware(
        CORSMiddleware,
        allow_origins=app_settings.cors_origins,
        allow_credentials=True,
        allow_methods=[
            "GET",
            "POST",
            "PUT",
            "PATCH",
            "DELETE",
            "OPTIONS",
        ],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "Accept",
        ],
        expose_headers=["X-Request-ID"],
    )

    application.add_middleware(
        RequestIDMiddleware,
    )

    application.include_router(
        api_router,
        prefix=app_settings.api_prefix,
    )

    application.add_api_route(
        "/health",
        health_check,
        methods=["GET"],
        tags=["Health"],
        include_in_schema=False,
    )

    application.mount(
        "/static",
        StaticFiles(directory=WEB_DIRECTORY),
        name="static",
    )

    dashboard_template = (WEB_DIRECTORY / "index.html").read_text(encoding="utf-8")

    dashboard_html = dashboard_template.replace(
        "__API_PREFIX__",
        escape(
            app_settings.api_prefix,
            quote=True,
        ),
    ).replace(
        "__DOCS_ENABLED__",
        "false" if is_production else "true",
    )

    @application.get(
        "/",
        response_class=HTMLResponse,
        include_in_schema=False,
    )
    async def root() -> HTMLResponse:
        """Serve the GeneWeaver research dashboard."""

        return HTMLResponse(
            content=dashboard_html,
            headers={
                "X-Content-Type-Options": "nosniff",
                "Referrer-Policy": "no-referrer",
                "Cache-Control": "no-store",
                "Content-Security-Policy": (
                    "default-src 'self'; "
                    "script-src 'self'; "
                    "style-src 'self'; "
                    "connect-src 'self'; "
                    "img-src 'self'; "
                    "object-src 'none'; "
                    "base-uri 'none'; "
                    "frame-ancestors 'none'"
                ),
            },
        )

    logger.info(
        "%s application configured successfully",
        app_settings.app_name,
    )

    return application


app = create_app()
