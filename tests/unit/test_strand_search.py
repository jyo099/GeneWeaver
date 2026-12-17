"""Regression tests for strand-aware sequence comparison."""

import pytest

from app.engine.strand_search import (
    MAX_REFERENCE_BASES,
    reverse_complement,
    search_both_strands,
)


@pytest.mark.parametrize(
    ("sequence", "expected"),
    [
        ("A", "T"),
        ("T", "A"),
        ("C", "G"),
        ("G", "C"),
        ("ACGT", "ACGT"),
        ("AAGC", "GCTT"),
        ("ACGN", "NCGT"),
        ("aagc", "GCTT"),
        ("", ""),
    ],
)
def test_reverse_complement(sequence, expected):
    assert reverse_complement(sequence) == expected


@pytest.mark.parametrize(
    "sequence",
    ["AXGT", "ACGU", "1234"],
)
def test_invalid_reverse_complement(sequence):
    with pytest.raises(ValueError):
        reverse_complement(sequence)


def test_reverse_complement_invalid_type():
    with pytest.raises(TypeError, match="DNA sequence must be a string"):
        reverse_complement(None)


def test_reverse_complement_round_trip():
    sequence = "ACGTNNGCTA"

    assert reverse_complement(reverse_complement(sequence)) == sequence


def test_forward_strand_match():
    matches = list(search_both_strands("AAGC", "TTAAGCAA"))

    forward = [match for match in matches if match.strand == "+"]

    assert len(forward) == 1
    assert forward[0].start == 2
    assert forward[0].end == 6
    assert forward[0].comparison.mismatch_count == 0


def test_reverse_strand_match():
    matches = list(search_both_strands("AAGC", "TTGCTTAA"))

    reverse = [match for match in matches if match.strand == "-"]

    assert len(reverse) == 1
    assert reverse[0].start == 2
    assert reverse[0].end == 6
    assert reverse[0].comparison.target_sequence == "AAGC"


def test_palindromic_sequence():
    matches = list(search_both_strands("ACGT", "ACGT"))

    assert len(matches) == 2

    assert {match.strand for match in matches} == {"+", "-"}


def test_no_matches():
    assert list(search_both_strands("AAAA", "CCCC")) == []


def test_short_reference():
    assert list(search_both_strands("ACGT", "AC")) == []


def test_ambiguous_reference():
    assert list(search_both_strands("ACGT", "ACNT")) == []


def test_coordinate_length():
    query = "AAGC"

    matches = list(
        search_both_strands(
            query,
            "AAGCTTGCTT",
        )
    )

    assert matches

    for match in matches:
        assert match.end - match.start == len(query)
        assert match.start >= 0
        assert match.end <= 10


def test_reference_size_limit():
    with pytest.raises(ValueError):
        list(
            search_both_strands(
                "ACGT",
                "A" * (MAX_REFERENCE_BASES + 1),
            )
        )


def test_invalid_query():
    with pytest.raises(ValueError):
        list(search_both_strands("AXGT", "ACGT"))


def test_invalid_threshold():
    with pytest.raises(ValueError):
        list(
            search_both_strands(
                "ACGT",
                "ACGT",
                max_mismatches=-1,
            )
        )
