"""Alignment job submission endpoint."""

from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.core.exceptions import (
    DatabaseOperationError,
    GeneWeaverError,
    ServiceUnavailableError,
)
from app.models.alignment import AlignmentJob
from app.models.database import get_db
from app.schemas.alignment import (
    AlignmentSubmissionRequest,
    AlignmentSubmissionResponse,
)
from app.schemas.errors import ErrorResponse
from app.worker.dispatcher import (
    AlignmentDispatchError,
    enqueue_alignment,
)

router = APIRouter()


@router.post(
    "/align",
    response_model=AlignmentSubmissionResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Submit an alignment job",
    responses={
        422: {"model": ErrorResponse},
        500: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
)
async def submit_alignment(
    payload: AlignmentSubmissionRequest,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db)],
) -> AlignmentSubmissionResponse:
    """Persist and dispatch a background alignment job."""

    settings = request.app.state.settings

    maximum_length = min(
        settings.max_sequence_length,
        256,
    )

    if len(payload.guide_sequence) > maximum_length:
        raise GeneWeaverError(
            message=(
                "Guide sequence exceeds the maximum allowed "
                f"length of {maximum_length} bases."
            ),
            code="VALIDATION_ERROR",
            status_code=422,
        )

    job = AlignmentJob(
        guide_sequence=payload.guide_sequence,
        pam_type=payload.pam_type,
        reference_genome=payload.reference_genome,
        reference_dataset_version=(payload.reference_dataset_version),
        reference_dataset_checksum=(payload.reference_dataset_checksum),
        algorithm_name=payload.algorithm_name,
        algorithm_version=payload.algorithm_version,
        compute_backend=(payload.compute_backend or settings.alignment_backend),
        parameters=payload.parameters,
        status="pending",
        progress=0,
    )

    try:
        session.add(job)
        await session.flush()

        job_id = job.id

        await session.commit()

    except SQLAlchemyError as exc:
        await session.rollback()
        raise DatabaseOperationError() from exc

    try:
        await run_in_threadpool(
            enqueue_alignment,
            job_id,
        )

    except AlignmentDispatchError as exc:
        try:
            job.status = "failed"
            job.error_message = "Background task dispatch failed."
            job.completed_at = datetime.now(timezone.utc)
            job.updated_at = datetime.now(timezone.utc)

            await session.commit()

        except SQLAlchemyError as database_exc:
            await session.rollback()
            raise DatabaseOperationError() from database_exc

        raise ServiceUnavailableError(
            message="Unable to dispatch the alignment job.",
            details={
                "job_id": str(job_id),
                "status": "failed",
            },
        ) from exc

    return AlignmentSubmissionResponse(
        job_id=job_id,
        status="pending",
        message="Alignment job accepted and queued for processing.",
    )
