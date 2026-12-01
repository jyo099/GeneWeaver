"""Response schemas for GeneWeaver alignment results."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

JobStatus = Literal[
    "pending",
    "running",
    "completed",
    "failed",
    "cancelled",
]


class AlignmentResultResponse(BaseModel):
    """Represent a stored genomic alignment result."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    chromosome: str
    start_position: int = Field(ge=0)
    end_position: int = Field(gt=0)
    strand: Literal["+", "-"]

    target_sequence: str
    pam_sequence: str

    mismatch_count: int = Field(ge=0)
    mismatch_positions: list[int]

    score: float | None = None
    score_components: dict[str, Any] | None = None

    result_metadata: dict[str, Any]
    created_at: datetime


class AlignmentJobResponse(BaseModel):
    """Represent the status and results of an alignment job."""

    job_id: UUID

    status: JobStatus
    progress: int = Field(ge=0, le=100)

    guide_sequence: str
    pam_type: str

    reference_genome: str
    reference_dataset_version: str
    reference_dataset_checksum: str | None = None

    algorithm_name: str
    algorithm_version: str
    compute_backend: str

    parameters: dict[str, Any]

    error_message: str | None = None

    created_at: datetime
    started_at: datetime | None = None
    completed_at: datetime | None = None
    updated_at: datetime

    total_results: int = Field(ge=0)
    results_truncated: bool = False

    results: list[AlignmentResultResponse] = Field(
        default_factory=list,
    )
