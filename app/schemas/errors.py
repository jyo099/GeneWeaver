"""Standard API error response schemas."""

from typing import Any

from pydantic import BaseModel, Field


class ErrorInformation(BaseModel):
    """Machine-readable error information."""

    code: str
    message: str

    details: dict[str, Any] = Field(
        default_factory=dict,
    )


class ErrorResponse(BaseModel):
    """Standard error response returned by GeneWeaver."""

    success: bool = False
    error: ErrorInformation
    request_id: str
