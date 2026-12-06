"""Tests for scientific execution readiness."""

import pytest

from app.services import alignment_readiness
from app.worker.processor import (
    LocalReferenceAlignmentProcessor,
    get_alignment_processor,
    is_alignment_processor_available,
)


def test_default_processor_is_available() -> None:
    """The local reference processor should be configured."""

    processor = get_alignment_processor()

    assert isinstance(
        processor,
        LocalReferenceAlignmentProcessor,
    )

    assert is_alignment_processor_available() is True


def test_unavailable_processor_readiness(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Unavailable execution must produce a clear status."""

    monkeypatch.setattr(
        alignment_readiness,
        "is_alignment_processor_available",
        lambda: False,
    )

    result = alignment_readiness.check_alignment_readiness()

    assert result.available is False

    assert result.code == "ALIGNMENT_PROCESSOR_UNAVAILABLE"

    assert "Reference-genome alignment is currently unavailable" in (result.message)


def test_configured_processor_readiness(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A configured processor can pass the configuration check."""

    monkeypatch.setattr(
        alignment_readiness,
        "is_alignment_processor_available",
        lambda: True,
    )

    result = alignment_readiness.check_alignment_readiness()

    assert result.available is True

    assert result.code == "PROCESSOR_CONFIGURED"

    assert result.message == ("Scientific alignment processor is configured.")
