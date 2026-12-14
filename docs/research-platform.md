
# GeneWeaver Research Platform

## Project Overview

GeneWeaver is a computational genomics research platform
designed to support genomic sequence comparison and
CRISPR off-target screening research.

The platform combines scientific computing, asynchronous
background processing, persistent storage and an interactive
web dashboard.

## Problem Statement

Genomic sequence analysis involves comparing biological
sequences against reference datasets to identify matching
and potentially mismatching regions.

Large genomic datasets introduce computational challenges
that motivate efficient algorithms and scalable processing.

## Proposed Solution

GeneWeaver provides a unified platform for submitting,
processing, tracking and reviewing genomic alignment jobs.

Its modular architecture establishes the foundation for
future GPU-accelerated genomic analysis.

## System Architecture

- FastAPI: REST API and application dashboard.
- NumPy: CPU-based scientific computation.
- CuPy: Optional GPU computation infrastructure.
- Biopython: Biological sequence parsing.
- Celery: Background task execution.
- Redis: Authenticated message broker.
- PostgreSQL: Persistent scientific result storage.
- SQLAlchemy: Database access.
- Alembic: Database schema migrations.
- Docker Compose: Containerized deployment.

## Implemented Features

1. FASTA and FASTQ sequence parsing.
2. CPU and GPU device detection infrastructure.
3. Vectorized Hamming distance computation.
4. Baseline sequence similarity scoring.
5. Local reference dataset validation.
6. Asynchronous alignment job submission.
7. Job progress and status tracking.
8. Persistent alignment result storage.
9. System health and resource monitoring.
10. Containerized application deployment.

## Dashboard Modules

### Overview

Provides application information and access to
the major research workflows.

### New Alignment

Allows users to submit supported genomic sequences
and configure alignment parameters.

### Job Tracking

Displays the execution status and progress of
submitted alignment jobs.

### Alignment Results

Displays matching reference regions, genomic coordinates,
mismatch counts and sequence similarity scores.

### System Monitoring

Displays available system and infrastructure information.

## Scientific Validation

The platform has successfully completed 330 automated
tests, including four live container deployment tests.

Validation covers sequence processing, scientific regression,
API integration, background execution and deployment.

The current reference processor performs bounded,
forward-strand sequence comparison using a sample dataset.

## Deployment

Start the application using:

    docker compose --env-file .env.compose up -d

Access the dashboard at:

    http://127.0.0.1:8000/

Access API documentation at:

    http://127.0.0.1:8000/docs

Stop the application using:

    docker compose --env-file .env.compose stop

## Current Limitations

The current implementation is a research prototype.

Genome-wide alignment, PAM-aware screening, reverse-strand
analysis and GPU performance validation remain future work.

Sequence similarity scores are not experimentally validated
CRISPR cleavage probabilities.

The platform is not intended for clinical decision-making.

## Future Development

- Reference genome management.
- High-performance genome indexing.
- PAM-aware and strand-specific alignment.
- Position-weighted scoring.
- GPU performance benchmarking.
- Interactive genomic visualizations.
- Scientific report generation.
- Production security and scalability.

## Conclusion

GeneWeaver establishes a modular and tested foundation
for computational genomics research by integrating
scientific algorithms, distributed processing,
persistent storage and an accessible web interface.
