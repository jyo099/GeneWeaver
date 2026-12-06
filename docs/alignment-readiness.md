
# Scientific Alignment Readiness

## Purpose

Prevent GeneWeaver from accepting alignment jobs when
scientific execution is unavailable.

## Current capabilities

- FASTA and FASTQ sequence parsing.
- CPU and optional CUDA compute backends.
- Vectorized Hamming distance.
- Baseline sequence similarity scoring.
- Redis-backed task dispatch.
- Persistent alignment job tracking.
- System resource monitoring.

## Current limitations

Reference-genome searching is not yet configured.

The existing sequence comparison engine must not be
represented as a validated genome-wide CRISPR alignment
engine.

## Submission behavior

When the scientific processor is unavailable, the
alignment submission endpoint returns HTTP 503 with
the error code ALIGNMENT_PROCESSOR_UNAVAILABLE.

No new alignment job is created or dispatched.

## Scientific requirements

A functional scientific processor requires:

- Verified reference dataset identity and version.
- Reference sequence integrity validation.
- Supported alignment semantics.
- Correct genomic coordinate handling.
- Scientifically validated results.
- Reproducible execution metadata.

## Safety and reproducibility

GeneWeaver must never fabricate alignment results,
processing progress or scientific performance metrics.
