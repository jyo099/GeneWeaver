"""Alignment job submission endpoint."""

from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.alignment import AlignmentJob
from app.models.database import get_db
from app.schemas.alignment import (
    AlignmentSubmissionRequest,
    AlignmentSubmissionResponse,
)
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
    description=(
        "Creates an alignment job and dispatches it to the "
        "background worker through Redis."
    ),
    response_description="The accepted alignment job.",
)
async def submit_alignment(
    payload: AlignmentSubmissionRequest,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db)],
) -> AlignmentSubmissionResponse:
    """
    Create and dispatch a background alignment job.

    The database transaction is committed before task dispatch.
    If dispatch fails, the persisted job is marked failed.
    """

    settings = request.app.state.settings

    if len(payload.guide_sequence) > settings.max_sequence_length:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                "Guide sequence exceeds the maximum allowed length of "
                f"{settings.max_sequence_length} bases."
            ),
        )

    job = AlignmentJob(
        guide_sequence=payload.guide_sequence,
        pam_type=payload.pam_type,
        reference_genome=payload.reference_genome,
        reference_dataset_version=payload.reference_dataset_version,
        reference_dataset_checksum=payload.reference_dataset_checksum,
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
        await session.commit()
        await session.refresh(job)

    except SQLAlchemyError as exc:
        await session.rollback()

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to create the alignment job.",
        ) from exc

    try:
        enqueue_alignment(job.id)

    except AlignmentDispatchError as exc:
        try:
            job.status = "failed"
            job.error_message = (
                "Background task dispatch failed. " "Please retry the submission."
            )
            job.completed_at = datetime.now(timezone.utc)
            job.updated_at = datetime.now(timezone.utc)

            await session.commit()

        except SQLAlchemyError:
            await session.rollback()

            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=(
                    "Task dispatch failed and the job status "
                    "could not be updated. Contact the administrator."
                ),
            ) from exc

        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "message": "Unable to dispatch the alignment job.",
                "job_id": str(job.id),
                "status": "failed",
            },
        ) from exc

    return AlignmentSubmissionResponse(
        job_id=job.id,
        status="pending",
        message="Alignment job accepted and queued for processing.",
    )
