
# Strand-Aware Sequence Comparison

## Overview

GeneWeaver provides a bounded DNA sequence comparison
module supporting both reference orientations.

The module reuses the existing sequence similarity
engine and maintains original reference coordinates.

## Features

- Forward and reverse orientation comparison.
- DNA reverse complement calculation.
- Original reference coordinate preservation.
- Existing mismatch calculation reuse.
- Ambiguous nucleotide handling.
- Bounded reference workload.
- Automated regression tests.

## Coordinate Convention

All returned coordinates use zero-based, half-open
intervals in the original reference sequence.

Target sequences are represented in the orientation
used for comparison.

## Scientific Limitations

This module performs sequence comparison only.

It does not establish biological editing activity,
PAM compatibility, clinical suitability or genome-wide
performance.

The implementation is currently CPU-based and is not
yet connected to the background alignment worker.
