"""Per-execution state: recorded checks, usage, retrievals, tool calls and the model."""

from __future__ import annotations

import threading
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Any

from replayeval.config import Config
from replayeval.models import Check
from replayeval.tracking.cost import calculate_cost
from replayeval.tracking.tokens import Usage, add_usage


@dataclass
class RunContext:
    config: Config
    model: str | None = None
    input: Any = None
    reference: list[Any] = field(default_factory=list)
    started: float = 0.0
    judge_seconds: float = 0.0
    checks: list[Check] = field(default_factory=list)
    answers: list[Any] = field(default_factory=list)
    usage: list[Usage] = field(default_factory=list)
    judge_costs: list[float | None] = field(default_factory=list)
    retrieved: list[str] = field(default_factory=list)
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    lost_records: bool = False
    model_was_read: bool = False

    @property
    def cost(self) -> float | None:
        """Cost in USD of the application's calls, or None if any of it is unknown."""
        costs = [u.cost for u in self.usage]
        known = [c for c in costs if c is not None]
        if self.lost_records or not known or len(known) != len(costs):
            return None
        return sum(known)


_CURRENT: ContextVar[RunContext | None] = ContextVar("replayeval_run", default=None)
# Threads started by the application do not inherit context variables. With one case
# running, their records belong to it; with several, the owner cannot be known.
_ACTIVE: list[RunContext] = []
_LOCK = threading.Lock()


def get_context() -> RunContext | None:
    return _CURRENT.get()


@contextmanager
def use_context(context: RunContext) -> Iterator[RunContext]:
    token = _CURRENT.set(context)
    with _LOCK:
        _ACTIVE.append(context)
    try:
        yield context
    finally:
        deactivate(context)
        _CURRENT.reset(token)


def deactivate(context: RunContext) -> None:
    with _LOCK:
        _ACTIVE[:] = [c for c in _ACTIVE if c is not context]


def _owner() -> RunContext | None:
    """The run to credit a record to, also from a thread the application started."""
    context = _CURRENT.get()
    if context is not None:
        return context
    with _LOCK:
        if len(_ACTIVE) == 1:
            return _ACTIVE[0]
        for active in _ACTIVE:
            active.lost_records = True
    return None


def current_model() -> str | None:
    """The model being evaluated (`--model`), or None to use your application's default."""
    with _LOCK:
        context = _CURRENT.get() or (_ACTIVE[0] if _ACTIVE else None)
    if context is None:
        return None
    context.model_was_read = True
    return context.model


def price(
    model: str, input_tokens: int, output_tokens: int, prices: Mapping[str, Any]
) -> float | None:
    return calculate_cost(model, input_tokens, output_tokens, prices)


def record_usage(
    model: str, input_tokens: int, output_tokens: int, cost_usd: float | None = None
) -> None:
    """Report one LLM call made by your application. Does nothing outside a replayeval run.

    Calls through the Anthropic and OpenAI SDKs are tracked automatically.
    """
    context = _owner()
    if context is None:
        return
    if cost_usd is None:
        cost_usd = price(model, input_tokens, output_tokens, context.config.prices)
    with _LOCK:
        add_usage(context.usage, Usage(model, input_tokens, output_tokens, cost_usd))


def record_tracked(usage: Usage | None, model: str) -> None:
    """Used by automatic SDK tracking. usage is None when the response had none."""
    context = _owner()
    if context is None:
        return
    with _LOCK:
        add_usage(context.usage, usage or Usage(model, 0, 0, None, auto=True))


def record_retrieval(*document_ids: str) -> None:
    """Report the documents your application retrieved."""
    context = _owner()
    if context is not None:
        context.retrieved.extend(str(d) for d in document_ids)


def record_tool_call(name: str, arguments: Mapping[str, Any] | None = None) -> None:
    """Report a tool your application ran."""
    context = _owner()
    if context is not None:
        context.tool_calls.append({"name": name, "arguments": dict(arguments or {})})
