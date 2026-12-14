"""Scientific regression tests for genome indexing."""

import pytest

from app.engine.genome_index import (
    MAX_REFERENCE_BASES,
    GenomeIndex,
    GenomePosition,
)


def test_exact_kmer_lookup():
    index = GenomeIndex(kmer_size=3)
    index.build({"chr1": "ATGCGTAC"})

    assert index.search("GCG") == (GenomePosition("chr1", 2, 5),)


def test_repeated_kmers():
    index = GenomeIndex(kmer_size=3)
    index.build({"chr1": "ATGATG"})

    assert index.search("ATG") == (
        GenomePosition("chr1", 0, 3),
        GenomePosition("chr1", 3, 6),
    )


def test_multiple_chromosomes():
    index = GenomeIndex(kmer_size=3)
    index.build(
        {
            "chr1": "ATGCCC",
            "chr2": "CCCATG",
        }
    )

    assert index.search("ATG") == (
        GenomePosition("chr1", 0, 3),
        GenomePosition("chr2", 3, 6),
    )


def test_missing_kmer():
    index = GenomeIndex(kmer_size=3)
    index.build({"chr1": "ATGCGT"})

    assert index.search("AAA") == ()


def test_case_normalization():
    index = GenomeIndex(kmer_size=3)
    index.build({"chr1": "atgcgt"})

    assert index.search("atg") == (GenomePosition("chr1", 0, 3),)


def test_ambiguous_reference_windows_are_skipped():
    index = GenomeIndex(kmer_size=3)
    index.build({"chr1": "ATGNCCC"})

    assert index.statistics()["indexed_positions"] == 2

    assert index.search("CCC") == (GenomePosition("chr1", 4, 7),)


def test_index_statistics():
    index = GenomeIndex(kmer_size=3)
    index.build({"chr1": "ATGATG"})

    assert index.statistics() == {
        "kmer_size": 3,
        "sequence_count": 1,
        "total_bases": 6,
        "unique_kmers": 3,
        "indexed_positions": 4,
    }


@pytest.mark.parametrize("size", [0, -1, 33, True, 2.5])
def test_invalid_kmer_size(size):
    with pytest.raises(ValueError):
        GenomeIndex(kmer_size=size)


def test_invalid_reference():
    index = GenomeIndex(kmer_size=3)

    with pytest.raises(ValueError):
        index.build({"chr1": "ATGXCC"})


def test_empty_reference():
    index = GenomeIndex(kmer_size=3)

    with pytest.raises(ValueError):
        index.build({})


def test_invalid_query_length():
    index = GenomeIndex(kmer_size=3)
    index.build({"chr1": "ATGCGT"})

    with pytest.raises(ValueError):
        index.search("AT")


def test_invalid_query_nucleotide():
    index = GenomeIndex(kmer_size=3)
    index.build({"chr1": "ATGCGT"})

    with pytest.raises(ValueError):
        index.search("ATN")


def test_search_before_build():
    index = GenomeIndex(kmer_size=3)

    with pytest.raises(RuntimeError):
        index.search("ATG")


def test_reference_shorter_than_kmer():
    index = GenomeIndex(kmer_size=5)
    index.build({"chr1": "ATG"})

    assert index.statistics()["indexed_positions"] == 0


def test_overlapping_matches():
    index = GenomeIndex(kmer_size=3)
    index.build({"chr1": "AAAAA"})

    assert index.search("AAA") == (
        GenomePosition("chr1", 0, 3),
        GenomePosition("chr1", 1, 4),
        GenomePosition("chr1", 2, 5),
    )


def test_reference_size_limit():
    index = GenomeIndex(kmer_size=3)

    with pytest.raises(ValueError):
        index.build(
            {
                "chr1": "A" * (MAX_REFERENCE_BASES + 1),
            }
        )


def test_rebuilding_replaces_previous_index():
    index = GenomeIndex(kmer_size=3)

    index.build({"chr1": "ATG"})
    index.build({"chr2": "CCC"})

    assert index.search("ATG") == ()
    assert index.search("CCC") == (GenomePosition("chr2", 0, 3),)


def test_failed_rebuild_preserves_valid_index():
    index = GenomeIndex(kmer_size=3)
    index.build({"chr1": "ATG"})

    with pytest.raises(ValueError):
        index.build({"chr2": "XXX"})

    assert index.search("ATG") == (GenomePosition("chr1", 0, 3),)


def test_index_matches_independent_reference_scan():
    sequences = {
        "chr1": "ATGCGTATGCGT",
        "chr2": "CCCATGNNATG",
    }

    index = GenomeIndex(kmer_size=3)
    index.build(sequences)

    for query in ("ATG", "GCG", "CCC", "AAA", "CGT"):
        expected = tuple(
            GenomePosition(chromosome, start, start + 3)
            for chromosome, sequence in sequences.items()
            for start in range(len(sequence) - 2)
            if sequence[start : start + 3] == query
        )

        assert index.search(query) == expected
