"""Validated reference genome discovery API."""

from fastapi import APIRouter, HTTPException
from starlette.concurrency import run_in_threadpool

from app.engine.genome_index import GenomeIndex
from app.services.reference_genome import (
    REFERENCE_ID,
    REFERENCE_VERSION,
    ReferenceGenomeError,
    load_reference,
)

router = APIRouter(
    prefix="/references",
    tags=["Reference Genomes"],
)


@router.get("")
async def list_reference_genomes() -> dict:
    """Discover available reference datasets."""

    try:
        dataset = await run_in_threadpool(
            load_reference,
            REFERENCE_ID,
            REFERENCE_VERSION,
        )

    except ValueError as exc:
        raise HTTPException(
            status_code=503,
            detail="Reference dataset is unavailable or invalid.",
        ) from exc

    sequences = [
        {
            "sequence_id": record.sequence_id,
            "length": len(record.sequence),
        }
        for record in dataset.records
    ]

    return {
        "total_references": 1,
        "references": [
            {
                "identifier": dataset.identifier,
                "version": dataset.version,
                "checksum": dataset.checksum,
                "checksum_algorithm": "SHA-256",
                "sequence_count": len(sequences),
                "total_bases": sum(sequence["length"] for sequence in sequences),
                "dataset_type": "local_sample",
                "validation_status": "validated",
                "sequences": sequences,
                "clinical_use": False,
            }
        ],
    }


def build_reference_statistics() -> dict:
    """Calculate indexing statistics from the actual reference."""

    dataset = load_reference(
        REFERENCE_ID,
        REFERENCE_VERSION,
    )

    index = GenomeIndex(kmer_size=8)

    index.build({record.sequence_id: record.sequence for record in dataset.records})

    return {
        "identifier": dataset.identifier,
        "version": dataset.version,
        "checksum": dataset.checksum,
        "index_type": "in_memory_kmer",
        "statistics": index.statistics(),
        "execution_backend": "cpu",
        "dataset_type": "local_sample",
    }


@router.get("/statistics")
async def reference_statistics() -> dict:
    """Return computed reference indexing statistics."""

    try:
        return await run_in_threadpool(
            build_reference_statistics,
        )

    except (ReferenceGenomeError, ValueError) as exc:
        raise HTTPException(
            status_code=503,
            detail="Reference statistics are unavailable.",
        ) from exc
