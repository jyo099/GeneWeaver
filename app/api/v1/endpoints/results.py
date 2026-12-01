"""Alignment job status and results retrieval endpoint."""

import logging
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.alignment import AlignmentJob, AlignmentResult
from app.models.database import get_db
from app.schemas.results import (
    AlignmentJobResponse,
    AlignmentResultResponse,
)

logger = logging.getLogger(__name__)

router = APIRouter()

MAX_RETURNED_RESULTS = 1000


@router.get(
    "/results/{job_id}",
    response_model=AlignmentJobResponse,
    status_code=status.HTTP_200_OK,
    summary="Retrieve alignment job status and results",
    description=(
        "Returns the current alignment job status, progress, "
        "execution metadata, and stored genomic results."
    ),
    responses={
        404: {"description": "Alignment job not found"},
        500: {"description": "Database retrieval failure"},
    },
)
async def get_alignment_results(
    job_id: UUID,
    session: Annotated[AsyncSession, Depends(get_db)],
) -> AlignmentJobResponse:
    """Retrieve a persisted alignment job and its results."""

    try:
        job = await session.get(
            AlignmentJob,
            job_id,
        )

        if job is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Alignment job not found.",
            )

        total_results = 0
        stored_results = []

        # Only expose finalized scientific results.
        if job.status == "completed":
            count_statement = (
                select(func.count())
                .select_from(AlignmentResult)
                .where(AlignmentResult.job_id == job_id)
            )

            total_results = int(await session.scalar(count_statement) or 0)

            results_statement = (
                select(AlignmentResult)
                .where(AlignmentResult.job_id == job_id)
                .order_by(
                    AlignmentResult.mismatch_count.asc(),
                    AlignmentResult.chromosome.asc(),
                    AlignmentResult.start_position.asc(),
                    AlignmentResult.id.asc(),
                )
                .limit(MAX_RETURNED_RESULTS)
            )

            result = await session.scalars(
                results_statement,
            )

            stored_results = list(result.all())

        return AlignmentJobResponse(
            job_id=job.id,
            status=job.status,
            progress=job.progress,
            guide_sequence=job.guide_sequence,
            pam_type=job.pam_type,
            reference_genome=job.reference_genome,
            reference_dataset_version=(job.reference_dataset_version),
            reference_dataset_checksum=(job.reference_dataset_checksum),
            algorithm_name=job.algorithm_name,
            algorithm_version=job.algorithm_version,
            compute_backend=job.compute_backend,
            parameters=job.parameters,
            error_message=(
                "Alignment processing failed. "
                "Consult the application logs for details."
                if job.status == "failed"
                else None
            ),
            created_at=job.created_at,
            started_at=job.started_at,
            completed_at=job.completed_at,
            updated_at=job.updated_at,
            total_results=total_results,
            results_truncated=(total_results > MAX_RETURNED_RESULTS),
            results=[
                AlignmentResultResponse.model_validate(item) for item in stored_results
            ],
        )

    except SQLAlchemyError as exc:
        logger.exception(
            "Unable to retrieve alignment job %s",
            job_id,
        )

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to retrieve alignment results.",
        ) from exc
