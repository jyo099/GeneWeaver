# GeneWeaver Error Handling and Research Dashboard

## Overview

GeneWeaver provides centralized exception handling,
request correlation identifiers and a browser-based
research workspace.

## Error response contract

Failed API requests return:

- success: false
- error.code: machine-readable error identifier
- error.message: safe user-facing message
- error.details: structured error information
- request_id: unique request correlation identifier

## Error codes

| Code | HTTP status |
|------|-------------|
| NOT_FOUND | 404 |
| JOB_NOT_FOUND | 404 |
| METHOD_NOT_ALLOWED | 405 |
| VALIDATION_ERROR | 422 |
| DATABASE_ERROR | 500 |
| INTERNAL_SERVER_ERROR | 500 |
| SERVICE_UNAVAILABLE | 503 |

## Request tracing

Each HTTP request receives a server-generated UUID.

The identifier is returned through the X-Request-ID
response header and standardized JSON error responses.

## Dashboard

Start the application using:

    uvicorn app.main:app --reload

Open:

    http://127.0.0.1:8000/

The dashboard supports:

- DNA sequence format validation.
- Sequence length and GC content calculation.
- Alignment job submission.
- Job UUID lookup.
- Automatic polling of active jobs.
- Stored result visualization.
- User-friendly API error messages.

## Scientific limitations

Sequence format validation does not establish biological
guide suitability.

GC content is calculated among known A, C, G and T bases.

Reference identifiers and compute backend selections are
requested configuration values.

Genome-wide scientific processing is not yet implemented.

No fabricated alignment results are displayed.

## Security limitations

Authentication and job ownership authorization remain
pending. Use this development build only in a trusted
local environment.

Unexpected error responses do not expose raw exceptions.

Request correlation is not a replacement for full
distributed tracing or secure production logging.

## Validation

    pytest tests/integration/test_error_handling.py -v

    pytest -v

Browser workflow testing is also required before release.
