"""Local reference sequence processing."""

from __future__ import annotations

from typing import Protocol

from sqlalchemy.ext.asyncio import AsyncSession

from app.engine.reference_search import (
    MAX_RESULTS,
    search_reference,
)
from app.models.alignment import AlignmentJob, AlignmentResult
from app.services.reference_genome import (
    REFERENCE_PATH,
    load_reference,
)


class AlignmentProcessorError(RuntimeError):
    """Base exception for processor failures."""


class AlignmentProcessorUnavailableError(AlignmentProcessorError):
    """Raised when processing is unavailable."""


class AlignmentProcessor(Protocol):
    """Interface for alignment processors."""

    async def process(
        self,
        job: AlignmentJob,
        session: AsyncSession,
    ) -> None:
        """Execute processing and persist results."""
        ...


class UnavailableAlignmentProcessor:
    """Reject processing when no reference is available."""

    async def process(
        self,
        job: AlignmentJob,
        session: AsyncSession,
    ) -> None:
        """Reject unsupported execution."""

        raise AlignmentProcessorUnavailableError(
            "Local reference dataset is unavailable."
        )


def validate_execution_parameters(
    guide_sequence: str,
    pam_type: str,
    compute_backend: str,
    parameters: dict,
) -> int:
    """Validate the supported development execution mode."""

    if not guide_sequence or not set(guide_sequence).issubset("ACGT"):
        raise AlignmentProcessorError("Sequence comparison requires A, C, G and T.")

    if pam_type.upper() != "NONE":
        raise AlignmentProcessorError(
            "The current sample comparison mode requires " "PAM specification NONE."
        )

    if compute_backend not in {"cpu", "auto"}:
        raise AlignmentProcessorError(
            "Local reference comparison currently supports CPU."
        )

    if set(parameters) - {"max_mismatches"}:
        raise AlignmentProcessorError("Unsupported execution parameters.")

    max_mismatches = parameters.get("max_mismatches", 0)

    if type(max_mismatches) is not int or not 0 <= max_mismatches <= len(
        guide_sequence
    ):
        raise AlignmentProcessorError("Invalid maximum mismatch count.")

    return max_mismatches


class LocalReferenceAlignmentProcessor:
    """Execute bounded local sequence comparison."""

    async def process(
        self,
        job: AlignmentJob,
        session: AsyncSession,
    ) -> None:
        """Calculate and persist actual comparison results."""

        max_mismatches = validate_execution_parameters(
            job.guide_sequence,
            job.pam_type,
            job.compute_backend,
            job.parameters,
        )

        dataset = load_reference(
            job.reference_genome,
            job.reference_dataset_version,
            job.reference_dataset_checksum,
        )

        job.reference_dataset_checksum = dataset.checksum
        job.compute_backend = "cpu"
        job.algorithm_name = "geneweaver-local-comparison"
        job.algorithm_version = "0.1.0"

        result_count = 0

        for record in dataset.records:
            for match in search_reference(
                query=job.guide_sequence,
                reference=record.sequence,
                max_mismatches=max_mismatches,
            ):
                result_count += 1

                if result_count > MAX_RESULTS:
                    raise AlignmentProcessorError(
                        "Result limit exceeded. " "Use a more restrictive query."
                    )

                comparison = match.comparison

                session.add(
                    AlignmentResult(
                        job_id=job.id,
                        chromosome=record.sequence_id,
                        start_position=match.start,
                        end_position=match.end,
                        strand="+",
                        target_sequence=(comparison.target_sequence),
                        pam_sequence="NONE",
                        mismatch_count=(comparison.mismatch_count),
                        mismatch_positions=list(comparison.mismatch_positions),
                        score=(comparison.similarity_percent),
                        score_components={
                            "similarity_percent": (comparison.similarity_percent),
                        },
                        result_metadata={
                            "analysis_type": ("local_sequence_comparison"),
                            "pam_evaluated": False,
                            "reference_checksum": (dataset.checksum),
                            "score_unit": "percent",
                        },
                    )
                )

        await session.flush()


def get_alignment_processor() -> AlignmentProcessor:
    """Return the configured local reference processor."""

    if REFERENCE_PATH.is_file():
        return LocalReferenceAlignmentProcessor()

    return UnavailableAlignmentProcessor()


def is_alignment_processor_available() -> bool:
    """Check whether a local processor can be selected."""

    return isinstance(
        get_alignment_processor(),
        LocalReferenceAlignmentProcessor,
    )
