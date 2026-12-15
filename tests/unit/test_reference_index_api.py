"""Reference intelligence API validation."""

import pytest
from fastapi import HTTPException

from app.api.v1.endpoints.references import (
    build_reference_statistics,
    reference_statistics,
)
from app.services.reference_genome import (
    REFERENCE_ID,
    REFERENCE_VERSION,
    load_reference,
)


def test_reference_statistics_identity():
    result = build_reference_statistics()

    assert result["identifier"] == REFERENCE_ID
    assert result["version"] == REFERENCE_VERSION


def test_reference_statistics_checksum():
    result = build_reference_statistics()

    dataset = load_reference(
        REFERENCE_ID,
        REFERENCE_VERSION,
    )

    assert result["checksum"] == dataset.checksum


def test_reference_statistics_total_bases():
    result = build_reference_statistics()

    dataset = load_reference(
        REFERENCE_ID,
        REFERENCE_VERSION,
    )

    assert result["statistics"]["total_bases"] == sum(
        len(record.sequence) for record in dataset.records
    )


def test_reference_statistics_sequence_count():
    result = build_reference_statistics()

    dataset = load_reference(
        REFERENCE_ID,
        REFERENCE_VERSION,
    )

    assert result["statistics"]["sequence_count"] == len(dataset.records)


def test_reference_statistics_independent_validation():
    dataset = load_reference(
        REFERENCE_ID,
        REFERENCE_VERSION,
    )

    result = build_reference_statistics()
    statistics = result["statistics"]

    kmers = []

    for record in dataset.records:
        sequence = record.sequence.upper()

        for start in range(len(sequence) - 7):
            window = sequence[start : start + 8]

            if set(window).issubset("ACGT"):
                kmers.append(window)

    assert statistics["kmer_size"] == 8
    assert statistics["indexed_positions"] == len(kmers)
    assert statistics["unique_kmers"] == len(set(kmers))


def test_reference_execution_metadata():
    result = build_reference_statistics()

    assert result["execution_backend"] == "cpu"
    assert result["index_type"] == "in_memory_kmer"
    assert result["dataset_type"] == "local_sample"


@pytest.mark.asyncio
async def test_reference_statistics_endpoint():
    result = await reference_statistics()

    assert result == build_reference_statistics()


@pytest.mark.asyncio
async def test_reference_statistics_unavailable(monkeypatch):
    def unavailable():
        raise ValueError("Reference unavailable.")

    monkeypatch.setattr(
        "app.api.v1.endpoints.references.build_reference_statistics",
        unavailable,
    )

    with pytest.raises(HTTPException) as exc:
        await reference_statistics()

    assert exc.value.status_code == 503
