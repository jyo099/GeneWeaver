"""Independent scientific regression tests for GeneWeaver."""

from __future__ import annotations

import random

import pytest

from app.engine.device_manager import DeviceManager
from app.engine.hamming import HammingDistanceEngine
from app.engine.off_target import OffTargetScoringEngine


def reference_hamming(query: str, target: str) -> int:
    """Calculate mismatch counts independently of GeneWeaver."""

    if len(query) != len(target):
        raise ValueError("Sequences must have equal lengths.")

    return sum(
        query_base != target_base
        for query_base, target_base in zip(query, target, strict=True)
    )


def reference_mismatch_positions(
    query: str,
    target: str,
) -> tuple[int, ...]:
    """Return independently calculated mismatch positions."""

    return tuple(
        index
        for index, (query_base, target_base) in enumerate(
            zip(query, target, strict=True)
        )
        if query_base != target_base
    )


@pytest.fixture
def hamming_engine() -> HammingDistanceEngine:
    """Provide a deterministic CPU alignment engine."""

    return HammingDistanceEngine(device_manager=DeviceManager(backend="cpu"))


@pytest.fixture
def scoring_engine() -> OffTargetScoringEngine:
    """Provide a deterministic CPU scoring engine."""

    return OffTargetScoringEngine(device_manager=DeviceManager(backend="cpu"))


@pytest.mark.parametrize(
    ("query", "target", "expected"),
    [
        ("A", "A", 0),
        ("A", "T", 1),
        ("ACGT", "ACGT", 0),
        ("ACGT", "TCGT", 1),
        ("ACGT", "ACGA", 1),
        ("ACGT", "AGGT", 1),
        ("AAAA", "TTTT", 4),
        ("ACGT", "TGCA", 4),
        ("ACGTACGT", "ACGTTCGT", 1),
        ("ACGTACGT", "TCGTACGA", 2),
        ("A" * 20, "A" * 20, 0),
        ("A" * 20, "T" * 20, 20),
    ],
)
def test_known_scientific_cases(
    hamming_engine: HammingDistanceEngine,
    query: str,
    target: str,
    expected: int,
) -> None:
    """Verify scientifically predictable mismatch counts."""

    assert reference_hamming(query, target) == expected
    assert hamming_engine.compute(query, target) == expected


@pytest.mark.parametrize(
    "sequence_length",
    [1, 4, 19, 20, 21, 32, 64, 128, 256],
)
def test_randomized_hamming_regression(
    hamming_engine: HammingDistanceEngine,
    sequence_length: int,
) -> None:
    """Compare optimized results with an independent baseline."""

    generator = random.Random(2026 + sequence_length)

    query = "".join(generator.choices("ACGT", k=sequence_length))

    targets = ["".join(generator.choices("ACGT", k=sequence_length)) for _ in range(64)]

    expected = [reference_hamming(query, target) for target in targets]

    actual = hamming_engine.compute_batch(query, targets)

    assert list(actual) == expected


@pytest.mark.parametrize("position", range(20))
def test_every_guide_mismatch_position(
    scoring_engine: OffTargetScoringEngine,
    position: int,
) -> None:
    """Verify mismatch coordinates at every guide position."""

    query = "A" * 20

    target = query[:position] + "C" + query[position + 1 :]

    result = scoring_engine.score(query, target)

    assert result.mismatch_count == 1

    assert tuple(result.mismatch_positions) == (position,)

    assert result.similarity_percent == pytest.approx(95.0)


@pytest.mark.parametrize("mismatch_count", range(21))
def test_similarity_score_boundaries(
    scoring_engine: OffTargetScoringEngine,
    mismatch_count: int,
) -> None:
    """Verify every possible mismatch count for a 20-base guide."""

    query = "A" * 20

    target = "C" * mismatch_count + "A" * (20 - mismatch_count)

    result = scoring_engine.score(query, target)

    expected_similarity = (1 - mismatch_count / len(query)) * 100

    assert result.mismatch_count == mismatch_count

    assert result.similarity_percent == pytest.approx(expected_similarity)

    assert 0 <= result.similarity_percent <= 100


@pytest.mark.parametrize("seed", [7, 42, 101, 2026])
def test_randomized_scoring_regression(
    scoring_engine: OffTargetScoringEngine,
    seed: int,
) -> None:
    """Validate scoring against independent calculations."""

    generator = random.Random(seed)

    query = "".join(generator.choices("ACGT", k=20))

    targets = ["".join(generator.choices("ACGT", k=20)) for _ in range(64)]

    results = scoring_engine.score_batch(query, targets)

    assert len(results) == len(targets)

    for target, result in zip(targets, results, strict=True):
        expected_count = reference_hamming(query, target)

        expected_positions = reference_mismatch_positions(query, target)

        expected_similarity = (1 - expected_count / len(query)) * 100

        assert result.target_sequence == target

        assert result.mismatch_count == expected_count

        assert tuple(result.mismatch_positions) == expected_positions

        assert result.similarity_percent == pytest.approx(expected_similarity)


def test_hamming_distance_symmetry(
    hamming_engine: HammingDistanceEngine,
) -> None:
    """Verify that Hamming distance is symmetric."""

    first = "ACGTACGTACGTACGTACGT"
    second = "TCGTACGTACGTACGTACGA"

    assert hamming_engine.compute(first, second) == hamming_engine.compute(
        second, first
    )


def test_hamming_triangle_inequality(
    hamming_engine: HammingDistanceEngine,
) -> None:
    """Verify the triangle inequality of Hamming distance."""

    first = "AAAA"
    second = "AACC"
    third = "CCCC"

    direct = hamming_engine.compute(first, third)

    intermediate = hamming_engine.compute(first, second) + hamming_engine.compute(
        second, third
    )

    assert direct <= intermediate


def test_batch_order_preservation(
    hamming_engine: HammingDistanceEngine,
) -> None:
    """Ensure batch processing preserves input ordering."""

    query = "AAAA"

    targets = [
        "TTTT",
        "AAAA",
        "AAAT",
        "AATT",
        "ATTT",
        "AAAA",
    ]

    assert list(hamming_engine.compute_batch(query, targets)) == [4, 0, 1, 2, 3, 0]


def test_batch_matches_individual_computation(
    hamming_engine: HammingDistanceEngine,
) -> None:
    """Ensure batch and individual execution are equivalent."""

    query = "ACGTACGT"

    targets = [
        "ACGTACGT",
        "TCGTACGT",
        "ACGTACGA",
        "TTTTTTTT",
    ]

    individual_results = [hamming_engine.compute(query, target) for target in targets]

    batch_results = hamming_engine.compute_batch(query, targets)

    assert list(batch_results) == individual_results


def test_repeated_execution_is_reproducible(
    scoring_engine: OffTargetScoringEngine,
) -> None:
    """Verify deterministic scientific results."""

    query = "ACGTACGTACGTACGTACGT"

    targets = [
        query,
        "TCGTACGTACGTACGTACGT",
        "ACGTACGTACGTACGTACGA",
        "A" * 20,
    ]

    first_run = scoring_engine.score_batch(query, targets)

    second_run = scoring_engine.score_batch(query, targets)

    assert len(first_run) == len(second_run)

    for first, second in zip(first_run, second_run, strict=True):
        assert first.target_sequence == second.target_sequence

        assert first.mismatch_count == second.mismatch_count

        assert first.mismatch_positions == second.mismatch_positions

        assert first.similarity_percent == pytest.approx(second.similarity_percent)


def test_exact_match_has_no_mismatch_positions(
    scoring_engine: OffTargetScoringEngine,
) -> None:
    """Ensure exact matches contain no false mismatch positions."""

    query = "ACGTACGTACGTACGTACGT"

    result = scoring_engine.score(query, query)

    assert result.mismatch_count == 0
    assert not result.mismatch_positions
    assert result.similarity_percent == pytest.approx(100.0)


def test_complete_mismatch_has_zero_similarity(
    scoring_engine: OffTargetScoringEngine,
) -> None:
    """Ensure completely different sequences score zero."""

    result = scoring_engine.score(
        "A" * 20,
        "T" * 20,
    )

    assert result.mismatch_count == 20

    assert tuple(result.mismatch_positions) == tuple(range(20))

    assert result.similarity_percent == pytest.approx(0.0)
