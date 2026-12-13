
# GeneWeaver Integration Testing

## 1. Purpose

GeneWeaver integration tests verify communication between
the application API, database, scientific processing engine,
background worker lifecycle, and results retrieval system.

## 2. Architecture Under Test

The integration workflow consists of:

1. Alignment request submission.
2. Request and reference dataset validation.
3. Persistent alignment job creation.
4. Background task dispatch boundary.
5. Scientific reference sequence comparison.
6. Database result persistence.
7. Job status and result retrieval.

## 3. Database Isolation

Integration tests use temporary SQLite databases.

The API and worker share the same temporary database
during each workflow test.

The development database and production databases
must not be modified by the integration test suite.

Temporary databases are managed through pytest fixtures.

## 4. Scientific Validation

The scientific processor performs actual local reference
sequence comparisons during integration tests.

Expected results are independently calculated using
standard Python sequence comparisons.

Validation includes:

- Exact sequence matches.
- Nucleotide mismatch counts.
- Zero-based mismatch positions.
- Zero-based half-open genomic coordinates.
- Sequence similarity scores.
- Reference dataset checksums.
- Actual computation backend.

## 5. Job Lifecycle

The supported successful lifecycle is:

    pending -> running -> completed

Failed processing follows:

    pending -> running -> failed

Dispatch failures may transition directly from pending
to failed.

Completed jobs must preserve their stored results during
sequential duplicate execution.

## 6. Failure Handling

Integration tests verify:

- Unsupported reference datasets.
- Invalid reference versions.
- Unsupported PAM specifications.
- Unsupported computation backends.
- Invalid mismatch thresholds.
- Unsupported execution parameters.
- Unknown job identifiers.
- Malformed job identifiers.
- Background dispatch failures.
- Scientific processing failures.
- Database rollback of partial scientific results.

## 7. Dashboard Validation

Dashboard integration tests verify:

- HTML accessibility.
- Essential workspace sections.
- Scientific limitations and disclaimers.
- Application health endpoints.
- Swagger API documentation.
- ReDoc API documentation.
- OpenAPI endpoint contracts.

## 8. Running Integration Tests

Run alignment workflow tests:

    pytest tests/integration/test_alignment_workflow.py -v

Run dashboard API tests:

    pytest tests/integration/test_dashboard_api.py -v

Run all integration tests:

    pytest tests/integration -v

Run the complete test suite:

    pytest -q

## 9. Acceptance Criteria

- Valid alignment requests return HTTP 202.
- Invalid execution requests do not create database jobs.
- Completed jobs expose actual scientific results.
- Pending and failed jobs do not expose scientific results.
- Reference checksums remain consistent.
- Sequential duplicate execution does not duplicate results.
- Failed scientific transactions roll back partial results.
- Independent jobs remain isolated.
- Dashboard and API documentation remain accessible.

## 10. Testing Limitations

The automated workflow tests replace external broker
dispatch with a controlled test boundary.

The real scientific processor and worker lifecycle
are executed directly.

These tests do not establish:

- Live Redis message delivery reliability.
- Celery worker process reliability.
- Concurrent duplicate task safety.
- Browser JavaScript execution correctness.
- GPU computation accuracy.
- Live PostgreSQL compatibility.
- Genome-wide CRISPR screening accuracy.
- Clinical or biological validity.
- Production-scale performance.

Live infrastructure and browser behavior require
additional smoke tests.

## 11. Future Improvements

Future integration testing will include:

- Docker Compose service integration.
- Live Redis and Celery execution.
- PostgreSQL integration testing.
- Browser-based dashboard automation.
- Concurrent alignment job execution.
- Job cancellation and retry validation.
- Production-scale scientific benchmarks.
