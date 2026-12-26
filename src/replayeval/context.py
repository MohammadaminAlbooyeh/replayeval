"""Per-execution state: recorded checks, token usage, cost and the model under test."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Any

from replayeval.config import Config
from replayeval.models import Check
from replayeval.tracking.cost import calculate_cost
from replayeval.tracking.tokens import Usage


@dataclass
class RunContext:
    config: Config
    model: str | None = None
    input: Any = None
    started: float = 0.0
    judge_seconds: float = 0.0
    checks: list[Check] = field(default_factory=list)
    answers: list[Any] = field(default_factory=list)
    usage: list[Usage] = field(default_factory=list)
    costs: list[float | None] = field(default_factory=list)
    model_was_read: bool = False

    @property
    def cost(self) -> float | None:
        """Total cost in USD, or None if it is unknown for any recorded call."""
        known = [c for c in self.costs if c is not None]
        if not known or len(known) != len(self.costs):
            return None
        return sum(known)


_CURRENT: ContextVar[RunContext | None] = ContextVar("replayeval_run", default=None)


def get_context() -> RunContext | None:
    return _CURRENT.get()


@contextmanager
def use_context(context: RunContext) -> Iterator[RunContext]:
    token = _CURRENT.set(context)
    try:
        yield context
    finally:
        _CURRENT.reset(token)


def current_model() -> str | None:
    """The model being evaluated (`--model`), or None to use your application's default."""
    context = get_context()
    if context is None:
        return None
    context.model_was_read = True
    return context.model


def record_usage(
    model: str, input_tokens: int, output_tokens: int, cost_usd: float | None = None
) -> None:
    """Report one LLM call made by your application. Does nothing outside a replayeval run."""
    context = get_context()
    if context is None:
        return
    context.usage.append(Usage(model, input_tokens, output_tokens))
    if cost_usd is None:
        cost_usd = calculate_cost(model, input_tokens, output_tokens, context.config.prices)
    context.costs.append(cost_usd)
