"""Request and response schemas for alignment jobs."""

from __future__ import annotations

from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class AlignmentSubmissionRequest(BaseModel):
    """Validate a new alignment-job submission."""

    model_config = ConfigDict(
        str_strip_whitespace=True,
        extra="forbid",
    )

    guide_sequence: str = Field(
        min_length=1,
        max_length=256,
        description="DNA sequence using A, C, G, T or N.",
        examples=["ACGTACGTACGTACGTACGT"],
    )

    pam_type: str = Field(
        default="NGG",
        min_length=1,
        max_length=32,
    )

    reference_genome: str = Field(
        min_length=1,
        max_length=128,
    )

    reference_dataset_version: str = Field(
        min_length=1,
        max_length=128,
    )

    reference_dataset_checksum: str | None = Field(
        default=None,
        max_length=128,
    )

    algorithm_name: str = Field(
        default="geneweaver-baseline",
        min_length=1,
        max_length=100,
    )

    algorithm_version: str = Field(
        default="0.1.0",
        min_length=1,
        max_length=50,
    )

    compute_backend: (
        Literal[
            "cpu",
            "gpu",
            "auto",
        ]
        | None
    ) = None

    parameters: dict[str, Any] = Field(
        default_factory=dict,
    )

    @field_validator("guide_sequence", mode="before")
    @classmethod
    def normalize_guide_sequence(
        cls,
        value: Any,
    ) -> Any:
        """Normalize DNA before applying length constraints."""

        if isinstance(value, str):
            return "".join(value.split()).upper()

        return value

    @field_validator("guide_sequence")
    @classmethod
    def validate_guide_sequence(
        cls,
        value: str,
    ) -> str:
        """Reject unsupported DNA symbols."""

        if not set(value).issubset(set("ACGTN")):
            raise ValueError("Guide sequence contains unsupported DNA symbols.")

        return value


class AlignmentSubmissionResponse(BaseModel):
    """Response returned after alignment job submission."""

    job_id: UUID
    status: Literal["pending"]
    message: str
