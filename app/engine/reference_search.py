"""Bounded reference sequence comparison engine."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

from app.engine.device_manager import DeviceManager
from app.engine.off_target import (
    OffTargetResult,
    OffTargetScoringEngine,
)

BATCH_SIZE = 512
MAX_RESULTS = 5_000


@dataclass(frozen=True, slots=True)
class ReferenceMatch:
    """One computed sequence comparison result."""

    start: int
    end: int
    comparison: OffTargetResult


def search_reference(
    query: str,
    reference: str,
    max_mismatches: int = 0,
) -> Iterator[ReferenceMatch]:
    """Compare equal-length windows in a local reference."""

    if not query or not set(query).issubset("ACGT"):
        raise ValueError("Query must contain only A, C, G and T.")

    if len(query) > 256:
        raise ValueError("Query exceeds the supported length.")

    if type(max_mismatches) is not int or not 0 <= max_mismatches <= len(query):
        raise ValueError("Invalid mismatch threshold.")

    engine = OffTargetScoringEngine(
        device_manager=DeviceManager(backend="cpu"),
        max_mismatches=max_mismatches,
    )

    query_length = len(query)
    window_count = max(
        0,
        len(reference) - query_length + 1,
    )

    for batch_start in range(0, window_count, BATCH_SIZE):
        batch_end = min(
            batch_start + BATCH_SIZE,
            window_count,
        )

        positions = []
        targets = []

        for position in range(batch_start, batch_end):
            target = reference[position : position + query_length]

            if not set(target).issubset("ACGT"):
                continue

            positions.append(position)
            targets.append(target)

        comparisons = engine.score_batch(
            query,
            targets,
        )

        for position, comparison in zip(
            positions,
            comparisons,
            strict=True,
        ):
            if comparison.is_candidate:
                yield ReferenceMatch(
                    start=position,
                    end=position + query_length,
                    comparison=comparison,
                )
