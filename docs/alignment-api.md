# GeneWeaver Alignment Submission API

## Endpoint

`POST /api/v1/align`

Submits a new alignment job for asynchronous processing.

## Request

Content-Type: `application/json`

Example:

```json
{
  "guide_sequence": "ACGTACGTACGTACGTACGT",
  "pam_type": "NGG",
  "reference_genome": "GRCh38",
  "reference_dataset_version": "v1",
  "algorithm_name": "geneweaver-baseline",
  "algorithm_version": "0.1.0",
  "compute_backend": "cpu",
  "parameters": {
    "max_mismatches": 3
  }
}