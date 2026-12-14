
"""Bounded k-mer indexing for genomic reference sequences."""

from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass


VALID_BASES = frozenset("ACGT")
REFERENCE_BASES = frozenset("ACGTN")

MAX_REFERENCE_BASES = 100_000
MAX_KMER_SIZE = 32


@dataclass(frozen=True, slots=True)
class GenomePosition:
    """Zero-based, half-open genomic coordinates."""

    chromosome: str
    start: int
    end: int


class GenomeIndex:
    """Build and query an in-memory exact-match k-mer index."""

    def __init__(self, kmer_size: int = 8) -> None:
        if (
            isinstance(kmer_size, bool)
            or not isinstance(kmer_size, int)
            or not 1 <= kmer_size <= MAX_KMER_SIZE
        ):
            raise ValueError(
                f"K-mer size must be between 1 and {MAX_KMER_SIZE}."
            )

        self._kmer_size = kmer_size
        self._index: dict[
            str, tuple[GenomePosition, ...]
        ] = {}

        self._sequence_count = 0
        self._total_bases = 0
        self._built = False

    @property
    def kmer_size(self) -> int:
        return self._kmer_size

    def build(self, sequences: Mapping[str, str]) -> None:
        """Build an index from named reference sequences."""

        if not sequences:
            raise ValueError("Reference sequences cannot be empty.")

        total_bases = 0

        for chromosome, sequence in sequences.items():
            if not isinstance(chromosome, str) or not chromosome.strip():
                raise ValueError("Invalid chromosome identifier.")

            if not isinstance(sequence, str) or not sequence:
                raise ValueError("Reference sequence cannot be empty.")

            total_bases += len(sequence)

            if total_bases > MAX_REFERENCE_BASES:
                raise ValueError("Reference size exceeds index limit.")

        new_index: dict[str, list[GenomePosition]] = defaultdict(list)

        for chromosome, sequence in sequences.items():
            normalized = sequence.upper()

            if not set(normalized).issubset(REFERENCE_BASES):
                raise ValueError("Invalid reference nucleotide.")

            window_count = len(normalized) - self.kmer_size + 1

            for start in range(window_count):
                end = start + self.kmer_size
                kmer = normalized[start:end]

                if not set(kmer).issubset(VALID_BASES):
                    continue

                new_index[kmer].append(
                    GenomePosition(
                        chromosome=chromosome,
                        start=start,
                        end=end,
                    )
                )

        self._index = {
            kmer: tuple(positions)
            for kmer, positions in new_index.items()
        }

        self._sequence_count = len(sequences)
        self._total_bases = total_bases
        self._built = True

    def search(self, kmer: str) -> tuple[GenomePosition, ...]:
        """Retrieve all exact forward-strand k-mer matches."""

        if not self._built:
            raise RuntimeError("Genome index has not been built.")

        if not isinstance(kmer, str):
            raise ValueError("K-mer must be a string.")

        normalized = kmer.upper()

        if len(normalized) != self.kmer_size:
            raise ValueError(
                f"Query must contain exactly {self.kmer_size} bases."
            )

        if not set(normalized).issubset(VALID_BASES):
            raise ValueError("Query must contain only A, C, G and T.")

        return self._index.get(normalized, ())

    def statistics(self) -> dict[str, int]:
        """Return actual reference indexing statistics."""

        if not self._built:
            raise RuntimeError("Genome index has not been built.")

        return {
            "kmer_size": self.kmer_size,
            "sequence_count": self._sequence_count,
            "total_bases": self._total_bases,
            "unique_kmers": len(self._index),
            "indexed_positions": sum(
                len(positions)
                for positions in self._index.values()
            ),
        }
