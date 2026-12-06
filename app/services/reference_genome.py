"""Bounded local reference dataset management."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from io import StringIO
from pathlib import Path

from app.engine.parser import ParsedSequence, parse_sequences

PROJECT_ROOT = Path(__file__).resolve().parents[2]

REFERENCE_ID = "sample-reference"
REFERENCE_VERSION = "v1"

REFERENCE_PATH = PROJECT_ROOT / "data" / "sample" / "test_genome.fasta"

MAX_REFERENCE_BYTES = 1_000_000
MAX_REFERENCE_BASES = 100_000


class ReferenceGenomeError(ValueError):
    """Raised for unavailable or invalid reference datasets."""


@dataclass(frozen=True, slots=True)
class ReferenceDataset:
    """Validated reference data and provenance."""

    identifier: str
    version: str
    checksum: str
    records: tuple[ParsedSequence, ...]


def load_reference(
    identifier: str,
    version: str,
    expected_checksum: str | None = None,
) -> ReferenceDataset:
    """Load a supported local reference dataset."""

    if identifier != REFERENCE_ID or version != REFERENCE_VERSION:
        raise ReferenceGenomeError(
            "Reference dataset is unavailable. " "Use sample-reference with version v1."
        )

    try:
        with REFERENCE_PATH.open("rb") as handle:
            content = handle.read(MAX_REFERENCE_BYTES + 1)
    except OSError as exc:
        raise ReferenceGenomeError(
            "The local reference FASTA file is unavailable."
        ) from exc

    if not content:
        raise ReferenceGenomeError("Reference file is empty.")

    if len(content) > MAX_REFERENCE_BYTES:
        raise ReferenceGenomeError("Reference file exceeds the development size limit.")

    checksum = hashlib.sha256(content).hexdigest()

    if expected_checksum is not None and expected_checksum.lower() != checksum:
        raise ReferenceGenomeError("Reference dataset checksum does not match.")

    records = []
    identifiers = set()
    total_bases = 0

    for record in parse_sequences(
        StringIO(content.decode("utf-8")),
        file_format="fasta",
        molecule_type="DNA",
        max_sequence_length=MAX_REFERENCE_BASES,
    ):
        if record.sequence_id in identifiers:
            raise ReferenceGenomeError("Duplicate reference sequence identifier.")

        if len(record.sequence_id) > 64:
            raise ReferenceGenomeError("Reference sequence identifier is too long.")

        identifiers.add(record.sequence_id)
        total_bases += record.length

        if total_bases > MAX_REFERENCE_BASES:
            raise ReferenceGenomeError("Reference exceeds the development base limit.")

        records.append(record)

    return ReferenceDataset(
        identifier=identifier,
        version=version,
        checksum=checksum,
        records=tuple(records),
    )
