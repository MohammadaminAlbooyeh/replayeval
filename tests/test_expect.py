"""Tests for the expect module."""

from replayeval.expect import contains, max_cost


def test_contains_match():
    assert contains("hello")("hello world") is True


def test_contains_no_match():
    assert contains("goodbye")("hello world") is False


def test_max_cost_within_limit():
    assert max_cost(1.0)(0.5) is True


def test_max_cost_over_limit():
    assert max_cost(1.0)(1.5) is False