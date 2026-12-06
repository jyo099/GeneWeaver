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
from app.engine.parser import SequenceParseError
from app.models.alignment import AlignmentJob
from app.models.database import get_db
from app.schemas.alignment import (
    AlignmentSubmissionRequest,
    AlignmentSubmissionResponse,
)
from app.schemas.errors import ErrorResponse
from app.services.alignment_readiness import (
    check_alignment_readiness,
)
from app.services.reference_genome import (
    ReferenceGenomeError,
    load_reference,
)
from app.worker.dispatcher import (
    AlignmentDispatchError,
    enqueue_alignment,
)
from app.worker.processor import (
    AlignmentProcessorError,
    validate_execution_parameters,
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
    """Validate, persist and dispatch an alignment job."""

    settings = request.app.state.settings

    maximum_length = min(
        settings.max_sequence_length,
        256,
    )

    # Validate guide sequence length.
    if len(payload.guide_sequence) > maximum_length:
        raise GeneWeaverError(
            message=(
                "Guide sequence exceeds the maximum allowed "
                f"length of {maximum_length} bases."
            ),
            code="VALIDATION_ERROR",
            status_code=422,
        )

    # Reject unsupported execution before creating a job.
    readiness = await run_in_threadpool(
        check_alignment_readiness,
    )

    if not readiness.available:
        raise GeneWeaverError(
            message=readiness.message,
            code=readiness.code,
            status_code=503,
        )

    # Determine the requested computation backend.
    compute_backend = payload.compute_backend or settings.alignment_backend

    # Validate execution parameters and reference dataset.
    try:
        validate_execution_parameters(
            payload.guide_sequence,
            payload.pam_type,
            compute_backend,
            payload.parameters,
        )

        dataset = await run_in_threadpool(
            load_reference,
            payload.reference_genome,
            payload.reference_dataset_version,
            payload.reference_dataset_checksum,
        )

    except (
        AlignmentProcessorError,
        ReferenceGenomeError,
        SequenceParseError,
        UnicodeError,
    ) as exc:
        raise GeneWeaverError(
            message=str(exc),
            code="INVALID_REFERENCE_EXECUTION",
            status_code=422,
        ) from exc

    # Create the job only after successful validation.
    job = AlignmentJob(
        guide_sequence=payload.guide_sequence,
        pam_type=payload.pam_type,
        reference_genome=payload.reference_genome,
        reference_dataset_version=(payload.reference_dataset_version),
        reference_dataset_checksum=dataset.checksum,
        algorithm_name="geneweaver-local-comparison",
        algorithm_version="0.1.0",
        compute_backend=compute_backend,
        parameters=payload.parameters,
        status="pending",
        progress=0,
    )

    # Persist the validated alignment job.
    try:
        session.add(job)

        await session.flush()

        job_id = job.id

        await session.commit()

    except SQLAlchemyError as exc:
        await session.rollback()

        raise DatabaseOperationError() from exc

    # Dispatch the job to the background worker.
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
