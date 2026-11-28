"""Request and response schemas for alignment jobs."""

from __future__ import annotations

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class AlignmentSubmissionRequest(BaseModel):
    """Validate a new alignment-job submission."""

    model_config = ConfigDict(str_strip_whitespace=True)

    guide_sequence: str = Field(
        min_length=1,
        description="DNA guide sequence using A, C, G, T, and optionally N.",
        examples=["ACGTACGTACGTACGTACGT"],
    )

    pam_type: str = Field(
        default="NGG",
        min_length=1,
        max_length=32,
        description="PAM specification for the requested alignment.",
    )

    reference_genome: str = Field(
        min_length=1,
        max_length=255,
        description="Identifier of the reference genome.",
    )

    reference_dataset_version: str = Field(
        min_length=1,
        max_length=255,
        description="Version of the reference genome dataset.",
    )

    reference_dataset_checksum: str | None = Field(
        default=None,
        max_length=255,
        description="Optional checksum identifying the reference dataset.",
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

    compute_backend: Literal["cpu", "gpu", "auto"] | None = None

    parameters: dict = Field(
        default_factory=dict,
        description="Additional alignment parameters.",
    )

    @field_validator("guide_sequence")
    @classmethod
    def validate_guide_sequence(cls, value: str) -> str:
        """Normalize and validate the submitted DNA sequence."""

        sequence = "".join(value.split()).upper()

        if not sequence:
            raise ValueError("Guide sequence cannot be empty.")

        invalid_bases = sorted(set(sequence) - set("ACGTN"))

        if invalid_bases:
            raise ValueError(
                "Guide sequence contains unsupported DNA symbols: "
                + ", ".join(invalid_bases)
            )

        return sequence

    @field_validator("pam_type", "reference_genome", "reference_dataset_version")
    @classmethod
    def validate_non_empty_identifiers(cls, value: str) -> str:
        """Reject identifiers containing only whitespace."""

        value = value.strip()

        if not value:
            raise ValueError("This field cannot be empty.")

        return value


class AlignmentSubmissionResponse(BaseModel):
    """Response returned after an alignment job is submitted."""

    job_id: UUID
    status: Literal["pending"]
    message: str
