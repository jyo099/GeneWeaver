
# Reference Intelligence

GeneWeaver integrates reference dataset discovery and
bounded k-mer indexing into its research dashboard.

## API

GET /api/v1/references/statistics

## Available Information

- Reference dataset identifier and version.
- SHA-256 dataset fingerprint.
- Reference sequence count.
- Total nucleotide bases.
- Unique k-mer count.
- Indexed genomic positions.
- K-mer size and computation backend.

## Scientific Integrity

Statistics are computed from the actual reference FASTA
dataset using the existing validated indexing engine.

An independent sequence scanning implementation is used
in regression tests to verify indexing statistics.

## Limitations

The current implementation uses an in-memory CPU index
with a maximum reference size of 100,000 bases.

The index is rebuilt for each statistics request.
It is not yet used to accelerate alignment execution.

Genome-wide performance and biological editing activity
are not established by these statistics.
