"""Execution, repeats and concurrency."""

from __future__ import annotations

import asyncio
import inspect
import statistics
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from replayeval.config import Config
from replayeval.context import RunContext, use_context
from replayeval.models import Case, Result


def run_once(case: Case, config: Config, model: str | None = None) -> tuple[Result, bool]:
    """Execute a case once. Also reports whether it read current_model()."""
    context = RunContext(config=config, model=model, input=case.input)
    result = Result(case_name=case.name)
    with use_context(context):
        context.started = time.perf_counter()
        try:
            takes_input = bool(inspect.signature(case.func).parameters)
            returned = case.func(case.input) if takes_input else case.func()
            if inspect.iscoroutine(returned):
                returned = asyncio.run(returned)
            result.output = context.answers[-1] if context.answers else returned
        except Exception as error:  # one broken case must not stop the run
            result.error = f"{type(error).__name__}: {error}"
            result.output = context.answers[-1] if context.answers else None
        result.seconds = time.perf_counter() - context.started - context.judge_seconds
    result.checks = context.checks
    result.cost = context.cost
    result.input_tokens = sum(u.input_tokens for u in context.usage)
    result.output_tokens = sum(u.output_tokens for u in context.usage)
    return result, context.model_was_read


def run_case(case: Case, config: Config, model: str | None = None) -> list[Result]:
    repeats = case.repeats or config.repeats
    return [run_once(case, config, model)[0] for _ in range(repeats)]


def run_all(
    cases: dict[str, Case], config: Config, model: str | None = None
) -> dict[str, list[Result]]:
    jobs = [c for c in cases.values() for _ in range(c.repeats or config.repeats)]
    with ThreadPoolExecutor(max_workers=config.concurrency) as pool:
        outcomes = list(pool.map(lambda c: run_once(c, config, model), jobs))
    if model is not None and not any(read for _, read in outcomes):
        raise RuntimeError(
            "--model has no effect: no case called replayeval.current_model(). "
            "Use it where your application picks a model."
        )
    results: dict[str, list[Result]] = {name: [] for name in cases}
    for result, _ in outcomes:
        results[result.case_name].append(result)
    return results


def summarize(
    cases: dict[str, Case], results: dict[str, list[Result]], config: Config
) -> dict[str, Any]:
    """Reduce results to the JSON-serializable form that is stored and compared."""
    summary: dict[str, Any] = {}
    for name, runs in results.items():
        case = cases[name]
        pass_rate = sum(r.passed for r in runs) / len(runs)
        costs = [r.cost for r in runs if r.cost is not None]
        failures = [f"{c.kind}: {c.detail}" for r in runs for c in r.checks if not c.passed]
        failures += [r.error for r in runs if r.error]
        failures += ["no checks ran" for r in runs if not r.checks and not r.error]
        summary[name] = {
            "input": case.input,
            "pass_rate": pass_rate,
            "passed": pass_rate >= (case.min_pass_rate or config.min_pass_rate),
            "runs": len(runs),
            "errors": sum(r.error is not None for r in runs),
            "failures": list(dict.fromkeys(failures)),
            "answers": [r.output for r in runs],
            "seconds": statistics.median(r.seconds for r in runs),
            "cost": statistics.mean(costs) if len(costs) == len(runs) else None,
            "tokens": statistics.mean(r.input_tokens + r.output_tokens for r in runs),
        }
    return summary
