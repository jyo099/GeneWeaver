"""Scientific validation tests for reference discovery."""

import pytest
from fastapi import HTTPException

from app.api.v1.endpoints.references import (
    list_reference_genomes,
)
from app.services.reference_genome import (
    REFERENCE_ID,
    REFERENCE_VERSION,
    load_reference,
)


@pytest.mark.asyncio
async def test_reference_identity():
    response = await list_reference_genomes()

    assert response["total_references"] == 1

    reference = response["references"][0]

    assert reference["identifier"] == REFERENCE_ID
    assert reference["version"] == REFERENCE_VERSION


@pytest.mark.asyncio
async def test_reference_checksum():
    response = await list_reference_genomes()

    dataset = load_reference(
        REFERENCE_ID,
        REFERENCE_VERSION,
    )

    reference = response["references"][0]

    assert reference["checksum"] == dataset.checksum
    assert len(reference["checksum"]) == 64
    assert reference["checksum_algorithm"] == "SHA-256"


@pytest.mark.asyncio
async def test_reference_sequence_count():
    response = await list_reference_genomes()

    dataset = load_reference(
        REFERENCE_ID,
        REFERENCE_VERSION,
    )

    reference = response["references"][0]

    assert reference["sequence_count"] == len(dataset.records)


@pytest.mark.asyncio
async def test_reference_total_bases():
    response = await list_reference_genomes()

    dataset = load_reference(
        REFERENCE_ID,
        REFERENCE_VERSION,
    )

    reference = response["references"][0]

    assert reference["total_bases"] == sum(
        len(record.sequence) for record in dataset.records
    )


@pytest.mark.asyncio
async def test_reference_sequence_metadata():
    response = await list_reference_genomes()

    dataset = load_reference(
        REFERENCE_ID,
        REFERENCE_VERSION,
    )

    expected = [
        {
            "sequence_id": record.sequence_id,
            "length": len(record.sequence),
        }
        for record in dataset.records
    ]

    assert response["references"][0]["sequences"] == expected


@pytest.mark.asyncio
async def test_reference_scientific_limitations():
    response = await list_reference_genomes()

    reference = response["references"][0]

    assert reference["clinical_use"] is False
    assert reference["dataset_type"] == "local_sample"
    assert reference["validation_status"] == "validated"


@pytest.mark.asyncio
async def test_unavailable_reference(monkeypatch):
    def unavailable_reference(*args, **kwargs):
        raise ValueError("Dataset unavailable")

    monkeypatch.setattr(
        "app.api.v1.endpoints.references.load_reference",
        unavailable_reference,
    )

    with pytest.raises(HTTPException) as exc:
        await list_reference_genomes()

    assert exc.value.status_code == 503
