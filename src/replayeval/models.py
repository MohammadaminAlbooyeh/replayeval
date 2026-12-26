"""Case and Result data models."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any


@dataclass
class Case:
    name: str
    func: Callable[..., Any]
    input: Any = None
    repeats: int | None = None
    min_pass_rate: float | None = None
    timeout: float | None = None
    known_failure: str | None = None
    file: str = ""


@dataclass
class Check:
    kind: str
    passed: bool
    detail: str = ""


@dataclass
class Result:
    """The outcome of one execution of a case."""

    case_name: str
    output: Any = None
    checks: list[Check] = field(default_factory=list)
    error: str | None = None
    seconds: float = 0.0
    cost: float | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    judge_cost: float | None = None
    judge_calls: int = 0

    @property
    def passed(self) -> bool:
        # A run that checked nothing has not shown anything, so it does not pass.
        return self.error is None and bool(self.checks) and all(c.passed for c in self.checks)
