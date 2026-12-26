"""Execution, repeats, and concurrency for test cases."""

from __future__ import annotations

from typing import Callable, Dict, List

from replayeval.config import Config
from replayeval.models import Case, Result


def run_case(case: Case, config: Config) -> List[Result]:
    """Run a single case repeatedly according to config.repeats."""
    results: List[Result] = []
    for _ in range(config.repeats):
        output = case.func()
        results.append(Result(case_name=case.name, output=output))
    return results


def run_all(cases: Dict[str, Case], config: Config) -> Dict[str, List[Result]]:
    """Run all cases and return results keyed by case name."""
    return {name: run_case(case, config) for name, case in cases.items()}