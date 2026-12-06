"""Scientific execution readiness checks."""

from __future__ import annotations

from dataclasses import dataclass

from app.worker.processor import (
    is_alignment_processor_available,
)


@dataclass(frozen=True, slots=True)
class AlignmentReadiness:
    """Scientific processor readiness information."""

    available: bool
    code: str
    message: str


def check_alignment_readiness() -> AlignmentReadiness:
    """Check whether scientific execution is supported."""

    if not is_alignment_processor_available():
        return AlignmentReadiness(
            available=False,
            code="ALIGNMENT_PROCESSOR_UNAVAILABLE",
            message=(
                "Reference-genome alignment is currently unavailable. "
                "A scientific alignment processor must be configured "
                "before submitting alignment jobs."
            ),
        )

    return AlignmentReadiness(
        available=True,
        code="PROCESSOR_CONFIGURED",
        message="Scientific alignment processor is configured.",
    )
