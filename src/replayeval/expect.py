"""Assertions: contains, judge, max_cost and the expect decorator."""

from __future__ import annotations

from typing import Callable, Optional


def contains(needle: str) -> Callable:
    """Return a predicate that checks whether `needle` is in the result text."""

    def predicate(result_text: str) -> bool:
        return needle in result_text

    return predicate


def judge(judge_fn: Callable[[str], bool]) -> Callable:
    """Return a predicate delegating to an LLM judge function."""
    return judge_fn


def max_cost(limit: float) -> Callable:
    """Return a predicate that asserts cost does not exceed `limit`."""

    def predicate(cost: float) -> bool:
        return cost <= limit

    return predicate


# Registry of expectations keyed by case name
_EXPECTATIONS: dict[str, list[Callable]] = {}


def expect(*predicates: Callable) -> Callable:
    """Decorator to attach expectation predicates to a test case.

    Usage:
        @expect("contains", needle="hi")
        def test_foo(result):
            pass
    """

    def decorator(func: Callable) -> Callable:
        name = func.__name__
        _EXPECTATIONS.setdefault(name, []).extend(predicates)
        return func

    return decorator


def get_expectations(name: str) -> list[Callable]:
    """Return the expectations registered for a case name."""
    return list(_EXPECTATIONS.get(name, []))