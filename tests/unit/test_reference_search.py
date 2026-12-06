"""Tests for local reference sequence comparison."""

import pytest

from app.engine.reference_search import search_reference


def test_exact_match():
    results = list(search_reference("ACGT", "TTACGTAA"))

    assert len(results) == 1
    assert results[0].start == 2
    assert results[0].end == 6
    assert results[0].comparison.mismatch_count == 0
    assert results[0].comparison.similarity_percent == 100


def test_no_match():
    results = list(search_reference("AAAA", "CCCC"))

    assert results == []


def test_short_reference():
    results = list(search_reference("ACGT", "AC"))

    assert results == []


def test_mismatch_count():
    results = list(
        search_reference(
            "ACGT",
            "ACGA",
            max_mismatches=1,
        )
    )

    assert len(results) == 1
    assert results[0].comparison.mismatch_count == 1
    assert results[0].comparison.mismatch_positions == (3,)
    assert results[0].comparison.similarity_percent == 75


def test_ambiguous_reference_window():
    results = list(search_reference("ACGT", "ACNT"))

    assert results == []


def test_invalid_query():
    with pytest.raises(ValueError):
        list(search_reference("AXGT", "ACGT"))


def test_invalid_mismatch_threshold():
    with pytest.raises(ValueError):
        list(
            search_reference(
                "ACGT",
                "ACGT",
                max_mismatches=-1,
            )
        )
