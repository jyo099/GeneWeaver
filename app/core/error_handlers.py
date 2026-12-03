"""Centralized exception handling for GeneWeaver."""

import logging
from http import HTTPStatus
from typing import Any
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException

from app.core.exceptions import GeneWeaverError
from app.schemas.errors import ErrorInformation, ErrorResponse

logger = logging.getLogger("geneweaver.errors")


ERROR_CODES = {
    400: "BAD_REQUEST",
    401: "UNAUTHORIZED",
    403: "FORBIDDEN",
    404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED",
    409: "CONFLICT",
    413: "PAYLOAD_TOO_LARGE",
    422: "VALIDATION_ERROR",
    429: "RATE_LIMIT_EXCEEDED",
    500: "INTERNAL_SERVER_ERROR",
    503: "SERVICE_UNAVAILABLE",
}


def get_request_id(request: Request) -> str:
    """Retrieve the current request correlation ID."""

    return getattr(
        request.state,
        "request_id",
        str(uuid4()),
    )


def build_error_response(
    request: Request,
    *,
    status_code: int,
    code: str,
    message: str,
    details: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    """Construct a consistent JSON error response."""

    request_id = get_request_id(request)

    response = ErrorResponse(
        error=ErrorInformation(
            code=code,
            message=message,
            details=details or {},
        ),
        request_id=request_id,
    )

    response_headers = dict(headers or {})
    response_headers["X-Request-ID"] = request_id

    return JSONResponse(
        status_code=status_code,
        content=response.model_dump(mode="json"),
        headers=response_headers,
    )


async def geneweaver_error_handler(
    request: Request,
    exc: GeneWeaverError,
) -> JSONResponse:
    """Handle expected application exceptions."""

    logger.log(
        logging.ERROR if exc.status_code >= 500 else logging.INFO,
        "Application error: code=%s request_id=%s",
        exc.code,
        get_request_id(request),
    )

    return build_error_response(
        request,
        status_code=exc.status_code,
        code=exc.code,
        message=exc.message,
        details=exc.details,
    )


async def http_error_handler(
    request: Request,
    exc: HTTPException,
) -> JSONResponse:
    """Handle HTTP errors from FastAPI and Starlette."""

    try:
        default_message = HTTPStatus(exc.status_code).phrase
    except ValueError:
        default_message = "Request failed."

    message = default_message

    if exc.status_code < 500 and isinstance(exc.detail, str):
        message = exc.detail

    return build_error_response(
        request,
        status_code=exc.status_code,
        code=ERROR_CODES.get(
            exc.status_code,
            "HTTP_ERROR",
        ),
        message=message,
        headers=exc.headers,
    )


async def validation_error_handler(
    request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    """Return validation errors without exposing submitted values."""

    issues = []

    for error in exc.errors():
        issues.append(
            {
                "field": ".".join(str(part) for part in error["loc"]),
                "type": error["type"],
                "message": "Invalid or missing value.",
            }
        )

    return build_error_response(
        request,
        status_code=422,
        code="VALIDATION_ERROR",
        message="Please correct the submitted input.",
        details={"issues": issues},
    )


async def database_error_handler(
    request: Request,
    exc: SQLAlchemyError,
) -> JSONResponse:
    """Handle unhandled database exceptions safely."""

    logger.error(
        "Database failure: type=%s request_id=%s",
        type(exc).__name__,
        get_request_id(request),
    )

    return build_error_response(
        request,
        status_code=500,
        code="DATABASE_ERROR",
        message="Unable to complete the database operation.",
    )


async def unexpected_error_handler(
    request: Request,
    exc: Exception,
) -> JSONResponse:
    """Handle unexpected application failures."""

    logger.error(
        "Unexpected failure: type=%s request_id=%s",
        type(exc).__name__,
        get_request_id(request),
    )

    return build_error_response(
        request,
        status_code=500,
        code="INTERNAL_SERVER_ERROR",
        message="An unexpected application error occurred.",
    )


def register_exception_handlers(
    application: FastAPI,
) -> None:
    """Register all application exception handlers."""

    application.add_exception_handler(
        GeneWeaverError,
        geneweaver_error_handler,
    )

    application.add_exception_handler(
        HTTPException,
        http_error_handler,
    )

    application.add_exception_handler(
        RequestValidationError,
        validation_error_handler,
    )

    application.add_exception_handler(
        SQLAlchemyError,
        database_error_handler,
    )

    application.add_exception_handler(
        Exception,
        unexpected_error_handler,
    )
