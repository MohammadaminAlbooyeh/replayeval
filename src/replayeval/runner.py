"""Execution, repeats, concurrency, timeouts and retries."""

from __future__ import annotations

import asyncio
import contextvars
import inspect
import json
import statistics
import threading
import time
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from replayeval.config import Config
from replayeval.context import RunContext, deactivate, use_context
from replayeval.models import Case, Result
from replayeval.tracking.sdk import tracking

_RETRY_STATUS = {429, 503, 529}
_RETRY_NAMES = {"RateLimitError", "OverloadedError"}


def retry_delay(error: BaseException, attempt: int) -> float | None:
    """Seconds to wait before retrying a rate-limited call, or None if not retryable."""
    if (
        getattr(error, "status_code", None) not in _RETRY_STATUS
        and type(error).__name__ not in _RETRY_NAMES
    ):
        return None
    headers = getattr(getattr(error, "response", None), "headers", None)
    try:
        delay = float(headers["retry-after"])  # type: ignore[index]
    except (TypeError, KeyError, ValueError):
        delay = 2.0**attempt
    return min(max(delay, 0.0), 30.0)


def _attempt(
    case: Case, config: Config, model: str | None, reference: list[Any]
) -> tuple[Result, RunContext, BaseException | None]:
    context = RunContext(config=config, model=model, input=case.input, reference=reference)
    returned: list[Any] = []
    failure: list[BaseException] = []

    def target() -> None:
        with use_context(context):
            context.started = time.perf_counter()
            try:
                takes_input = bool(inspect.signature(case.func).parameters)
                value = case.func(case.input) if takes_input else case.func()
                if inspect.iscoroutine(value):
                    value = asyncio.run(value)
                returned.append(value)
            except BaseException as error:  # one broken case must not stop the run
                failure.append(error)

    timeout = config.timeout if case.timeout is None else case.timeout
    started = time.perf_counter()
    # A thread cannot be killed, so a stuck case is abandoned in a daemon thread.
    thread = threading.Thread(target=contextvars.copy_context().run, args=(target,), daemon=True)
    thread.start()
    thread.join(timeout or None)

    result = Result(case_name=case.name)
    error: BaseException | None = failure[0] if failure else None
    if thread.is_alive():
        deactivate(context)
        error = TimeoutError(f"case did not finish within {timeout}s")
    result.seconds = time.perf_counter() - started - context.judge_seconds
    result.checks = list(context.checks)
    if error is not None:
        result.error = f"{type(error).__name__}: {error}"
    if context.answers:
        result.output = context.answers[-1]
    elif returned:
        result.output = returned[0]
    result.cost = context.cost
    result.input_tokens = sum(u.input_tokens for u in context.usage)
    result.output_tokens = sum(u.output_tokens for u in context.usage)
    result.judge_calls = len(context.judge_costs)
    judged = [c for c in context.judge_costs if c is not None]
    result.judge_cost = sum(judged) if len(judged) == len(context.judge_costs) else None
    return result, context, error


def run_once(
    case: Case, config: Config, model: str | None = None, reference: list[Any] | None = None
) -> tuple[Result, bool]:
    """Execute a case, retrying rate limits. Also reports whether it read current_model()."""
    attempt = 0
    while True:
        result, context, error = _attempt(case, config, model, reference or [])
        delay = None if error is None else retry_delay(error, attempt)
        if delay is None or attempt >= config.retries:
            return result, context.model_was_read
        attempt += 1
        time.sleep(delay)


def run_case(case: Case, config: Config, model: str | None = None) -> list[Result]:
    repeats = case.repeats or config.repeats
    with tracking(config.auto_track):
        return [run_once(case, config, model)[0] for _ in range(repeats)]


def run_all(
    cases: dict[str, Case],
    config: Config,
    model: str | None = None,
    references: Mapping[str, list[Any]] | None = None,
) -> dict[str, list[Result]]:
    """Run every case. references maps case names to their baseline answers."""
    jobs = [c for c in cases.values() for _ in range(c.repeats or config.repeats)]
    references = references or {}
    with tracking(config.auto_track), ThreadPoolExecutor(config.concurrency) as pool:
        outcomes = list(
            pool.map(lambda c: run_once(c, config, model, references.get(c.name)), jobs)
        )
    if model is not None and not any(read for _, read in outcomes):
        raise RuntimeError(
            "--model has no effect: no case called replayeval.current_model(). "
            "Use it where your application picks a model."
        )
    results: dict[str, list[Result]] = {name: [] for name in cases}
    for result, _ in outcomes:
        results[result.case_name].append(result)
    return results


def _dump(value: Any) -> Any:
    model_dump = getattr(value, "model_dump", None)
    return model_dump(mode="json") if callable(model_dump) else str(value)


def jsonable(value: Any) -> Any:
    """Plain JSON data, so that masking sees inside every object before it is saved."""
    try:
        return json.loads(json.dumps(value, default=_dump))
    except (TypeError, ValueError):
        return str(value)


def _mean(values: list[float | None]) -> float | None:
    known = [v for v in values if v is not None]
    return statistics.mean(known) if known and len(known) == len(values) else None


def summarize(
    cases: dict[str, Case], results: dict[str, list[Result]], config: Config
) -> dict[str, Any]:
    """Reduce results to the JSON-serializable form that is stored and compared."""
    summary: dict[str, Any] = {}
    for name, runs in results.items():
        case = cases[name]
        pass_rate = sum(r.passed for r in runs) / len(runs)
        failures = [f"{c.kind}: {c.detail}" for r in runs for c in r.checks if not c.passed]
        failures += [r.error for r in runs if r.error]
        failures += ["no checks ran" for r in runs if not r.checks and not r.error]
        judged = any(r.judge_calls for r in runs)
        summary[name] = {
            "file": case.file,
            "input": jsonable(case.input),
            "known_failure": case.known_failure,
            "pass_rate": pass_rate,
            "passed": pass_rate >= (case.min_pass_rate or config.min_pass_rate),
            "runs": len(runs),
            "errors": sum(r.error is not None for r in runs),
            "failures": list(dict.fromkeys(failures)),
            "answers": [jsonable(r.output) for r in runs],
            "seconds": statistics.median(r.seconds for r in runs),
            "cost": _mean([r.cost for r in runs]),
            "judge_cost": _mean([r.judge_cost for r in runs]) if judged else None,
            "judge_calls": sum(r.judge_calls for r in runs),
            "tokens": statistics.mean(r.input_tokens + r.output_tokens for r in runs),
        }
    return summary
