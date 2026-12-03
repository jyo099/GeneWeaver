"""Application-specific exceptions for GeneWeaver."""

from typing import Any


class GeneWeaverError(Exception):
    """Base exception for expected application failures."""

    def __init__(
        self,
        message: str,
        *,
        code: str,
        status_code: int,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)

        self.message = message
        self.code = code
        self.status_code = status_code
        self.details = details or {}


class JobNotFoundError(GeneWeaverError):
    """Raised when an alignment job does not exist."""

    def __init__(self) -> None:
        super().__init__(
            message="Alignment job not found.",
            code="JOB_NOT_FOUND",
            status_code=404,
        )


class DatabaseOperationError(GeneWeaverError):
    """Raised when a database operation fails."""

    def __init__(self) -> None:
        super().__init__(
            message="Unable to complete the database operation.",
            code="DATABASE_ERROR",
            status_code=500,
        )


class ServiceUnavailableError(GeneWeaverError):
    """Raised when a required service is unavailable."""

    def __init__(
        self,
        message: str = "A required service is unavailable.",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message=message,
            code="SERVICE_UNAVAILABLE",
            status_code=503,
            details=details,
        )
