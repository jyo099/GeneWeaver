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