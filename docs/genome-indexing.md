
# Reference Genome Indexing

## Overview

GeneWeaver implements an in-memory k-mer index for
efficient exact-match genomic sequence retrieval.

A k-mer is a nucleotide subsequence of length k.

The indexing engine maps each valid k-mer to its
corresponding genomic positions.

## Features

- Configurable k-mer sizes from 1 to 32.
- Multiple reference sequence support.
- Exact nucleotide matching.
- Overlapping and repeated sequence detection.
- Zero-based, half-open genomic coordinates.
- Case-insensitive nucleotide handling.
- Ambiguous reference window exclusion.
- Input validation and bounded memory workload.
- Dynamically calculated indexing statistics.

## Computational Complexity

For a reference containing N bases and k-mer size k,
index construction requires approximately O(Nk) time.

Dictionary-based lookup requires approximately O(k)
expected time, excluding traversal of returned matches.

The index stores genomic positions and unique k-mer keys.

## Scientific Validation

The indexing implementation is tested against an
independent reference scanning method.

Tests cover repeated sequences, overlapping matches,
multiple chromosomes, invalid inputs, ambiguous bases,
coordinate correctness and index rebuilding.

## Current Limitations

The current index supports a maximum of 100,000
reference bases per build.

It supports exact forward-strand matching only.

The index is not yet connected to the alignment worker.
PAM-aware searching, approximate matching, reverse-strand
analysis and GPU acceleration remain future milestones.

Performance improvements require empirical benchmarking
before quantitative speedup claims can be made.
