
# GeneWeaver Scientific Validation

## 1. Purpose

GeneWeaver implements automated scientific regression tests
to verify computational correctness, deterministic execution,
database compatibility, and result reproducibility.

## 2. Validation Scope

The current validation suite covers:

- Hamming distance calculations.
- Exact sequence matching.
- Single and multiple nucleotide mismatches.
- Zero-based mismatch positions.
- Sequence similarity calculations.
- Batch processing consistency.
- Deterministic randomized sequence comparisons.
- Mathematical properties of Hamming distance.
- SQLite worker database connectivity.
- PostgreSQL connection argument configuration.
- Database transaction persistence and rollback.

## 3. Independent Reference Implementation

Optimized GeneWeaver calculations are compared against
an independent Python implementation.

Hamming distance is defined as the number of positions
at which two equal-length sequences differ.

Sequence similarity is calculated as:

Similarity (%) = (1 - mismatches / sequence_length) * 100

Mismatch positions use zero-based indexing.

## 4. Expected Scientific Results

| Query | Target | Mismatches | Similarity |
|---|---|---:|---:|
| ACGT | ACGT | 0 | 100% |
| ACGT | ACGA | 1 | 75% |
| AAAA | AATT | 2 | 50% |
| AAAA | ATTT | 3 | 25% |
| AAAA | TTTT | 4 | 0% |

## 5. Reproducibility

Randomized regression tests use fixed random seeds.

The same input sequences must produce consistent mismatch
counts, mismatch positions, and similarity scores.

Tests explicitly select CPU execution to avoid dependence
on GPU hardware availability.

## 6. Database Compatibility

SQLite uses SQLite-compatible timeout parameters.

PostgreSQL connection configuration is tested independently
without requiring a running PostgreSQL server.

Temporary and in-memory databases are used to avoid
modifying development or production datasets.

## 7. Running Validation

Run scientific regression tests:

    pytest tests/unit/test_scientific_regression.py -v

Run worker database regression tests:

    pytest tests/unit/test_worker_database_engine.py -v

Run the complete project test suite:

    pytest -q

## 8. Acceptance Criteria

- All existing tests continue to pass.
- Independent mismatch calculations agree with the engine.
- Similarity scores remain between zero and 100 percent.
- Mismatch coordinates are accurate.
- Batch execution preserves input ordering.
- Repeated execution produces consistent results.
- SQLite connections use compatible arguments.
- Database transactions preserve committed data.
- Uncommitted database writes are rolled back.

## 9. Scientific Limitations

The current implementation provides baseline sequence
comparison and local reference search capabilities.

These tests do not establish:

- Clinical validity.
- Biological off-target activity prediction.
- Genome-wide CRISPR screening accuracy.
- PAM-aware alignment accuracy.
- Reverse-strand alignment accuracy.
- GPU and CPU numerical equivalence.
- Live PostgreSQL connectivity.
- Production-scale performance.

Sequence similarity scores must not be interpreted as
clinical probabilities or experimentally validated
off-target risk scores.

## 10. Future Validation

Future development will introduce:

- Reference genome coordinate regression tests.
- Reference checksum and provenance validation.
- PAM-aware alignment benchmarks.
- Reverse-strand alignment tests.
- CPU and GPU equivalence testing.
- Public genomic benchmark datasets.
- Performance and memory consumption measurements.
- End-to-end scientific report validation.

GeneWeaver is intended for computational research
and software development purposes.
