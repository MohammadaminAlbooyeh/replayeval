"""Tests for the compare module."""

from replayeval.compare import compare


def test_compare_match():
    result = compare({"a": 1}, {"a": 1})
    assert result["passed"] is True


def test_compare_mismatch():
    result = compare({"a": 1}, {"a": 2})
    assert result["passed"] is False