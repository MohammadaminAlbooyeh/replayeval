"""Test case decorator and registry."""

from __future__ import annotations

import hashlib
import inspect
from collections.abc import Callable
from pathlib import Path
from typing import Any, TypeVar

from replayeval.models import Case

F = TypeVar("F", bound=Callable[..., Any])

_REGISTRY: dict[str, Case] = {}


def case(
    input: Any = None,
    *,
    name: str | None = None,
    repeats: int | None = None,
    min_pass_rate: float | None = None,
) -> Callable[[F], F]:
    """Register a test case. `input` is passed to the function as its only argument.

    @case("What is the refund period?")
    def test_refund(question): ...
    """

    def decorator(func: F) -> F:
        key = name or _default_name(func, input)
        if key in _REGISTRY:
            raise ValueError(f"Duplicate case name: {key!r}. Pass a unique name=.")
        _REGISTRY[key] = Case(key, func, input, repeats, min_pass_rate)
        func.__test__ = False  # type: ignore[attr-defined]  # not a pytest test
        return func

    return decorator


def _default_name(func: Callable[..., Any], input: Any) -> str:
    path = Path(inspect.getfile(func)).resolve()
    if path.is_relative_to(Path.cwd()):
        path = path.relative_to(Path.cwd())
    else:
        path = Path(path.name)
    key = f"{path.with_suffix('').as_posix()}::{func.__name__}"
    if input is not None:
        key += f"[{hashlib.sha1(repr(input).encode()).hexdigest()[:8]}]"
    return key


def get_case(name: str) -> Case | None:
    return _REGISTRY.get(name)


def list_cases() -> dict[str, Case]:
    return dict(_REGISTRY)


def clear_cases() -> None:
    _REGISTRY.clear()
