"""Strand-aware local DNA sequence comparison."""

from collections.abc import Iterator
from dataclasses import dataclass

from app.engine.off_target import OffTargetResult
from app.engine.reference_search import search_reference

MAX_REFERENCE_BASES = 100_000

DNA_COMPLEMENT = str.maketrans(
    "ACGTN",
    "TGCAN",
)


@dataclass(frozen=True, slots=True)
class StrandMatch:
    """Sequence match in original reference coordinates."""

    start: int
    end: int
    strand: str
    comparison: OffTargetResult


def reverse_complement(sequence: str) -> str:
    """Return the reverse complement of a DNA sequence."""

    if not isinstance(sequence, str):
        raise ValueError("DNA sequence must be a string.")

    normalized = sequence.upper()

    if not set(normalized).issubset("ACGTN"):
        raise ValueError("Unsupported DNA nucleotide.")

    return normalized.translate(DNA_COMPLEMENT)[::-1]


def search_both_strands(
    query: str,
    reference: str,
    max_mismatches: int = 0,
) -> Iterator[StrandMatch]:
    """Compare a query against both reference orientations."""

    if not isinstance(reference, str):
        raise ValueError("Reference must be a DNA string.")

    if len(reference) > MAX_REFERENCE_BASES:
        raise ValueError("Reference exceeds the supported limit.")

    normalized = reference.upper()
    reverse = reverse_complement(normalized)

    reference_length = len(normalized)

    for match in search_reference(
        query=query,
        reference=normalized,
        max_mismatches=max_mismatches,
    ):
        yield StrandMatch(
            start=match.start,
            end=match.end,
            strand="+",
            comparison=match.comparison,
        )

    for match in search_reference(
        query=query,
        reference=reverse,
        max_mismatches=max_mismatches,
    ):
        yield StrandMatch(
            start=reference_length - match.end,
            end=reference_length - match.start,
            strand="-",
            comparison=match.comparison,
        )
