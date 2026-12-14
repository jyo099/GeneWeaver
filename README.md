# GeneWeaver: GPU-Accelerated CRISPR Alignment Engine

High-throughput REST API and CUDA/NumPy vectorised sequence alignment service designed for rapid off-target detection in CRISPR-Cas9 guide RNA (gRNA) workflows.

## Architecture Overview
- **API Layer:** Asynchronous FastAPI service with OpenAPI documentation.
- **Alignment Engine:** Parallelised Hamming distance and mismatch scoring kernels.
- **Persistence & Caching:** PostgreSQL job tracking and Redis reference genome indexing.


GeneWeaver Web Application
React · TypeScript · Responsive scientific interface

Research dashboard

Projects, analyses, history, reports

Analysis workspace

Guide RNA, PAM, genome and parameters

Live job monitor

Progress, status, errors and execution time

Scientific results

Off-targets, scores, genomic coordinates



FastAPI application and REST API

Authentication · Validation · API contracts · SSE progress events

Redis + worker

Queue · Cache · Job execution

PostgreSQL

Jobs · Results · Provenance · Users



Scientific compute engine

FASTA/FASTQ · Genome indexing · Alignment · CRISPR off-target scoring · CPU/GPU



## Research Platform Documentation

GeneWeaver provides an integrated research dashboard
for genomic sequence comparison, asynchronous job
execution and scientific result management.

### Validated Development Milestone

- 330 automated tests passed.
- Four live container deployment tests passed.
- PostgreSQL and Redis integration validated.
- Background alignment execution validated.
- Persistent scientific result storage validated.
- Docker Compose deployment validated.

### Documentation

- [Research Platform](docs/research-platform.md)
- [Scientific Validation](docs/scientific-validation.md)
- [Integration Testing](docs/integration-testing.md)
- [Docker Deployment](docs/docker-deployment.md)

### Release Status

GeneWeaver is currently an experimental research
platform under active development. Scientific results
must be interpreted within the documented limitations.


## Reference Genome Discovery

GeneWeaver provides a reference dataset discovery API
that exposes validated genomic metadata.

Endpoint:

    GET /api/v1/references

Supported information:

- Reference dataset identifier and version.
- Reference sequence identifiers.
- Individual sequence lengths.
- Total nucleotide bases.
- SHA-256 integrity checksum.
- Dataset validation status.
- Scientific usage limitations.

Metadata is calculated dynamically from the actual
reference FASTA dataset rather than hardcoded results.

The current implementation supports the bundled local
sample reference dataset for research and development.



## Reference Genome Indexing

GeneWeaver includes a bounded k-mer indexing engine
for efficient exact-match reference sequence lookup.

The engine supports configurable k-mer sizes,
multiple reference sequences, overlapping matches,
validated genomic coordinates and indexing statistics.

This module establishes the foundation for future
indexed CRISPR alignment and candidate retrieval.

See [Genome Indexing](docs/genome-indexing.md)
for implementation details and scientific limitations.
