"""Tests for the runner module."""

from replayeval.runner import run_case
from replayeval.models import Case
from replayeval.config import Config


def test_run_case_repeats():
    calls = []

    def func():
        calls.append(1)
        return {"ok": True}

    case = Case(name="test", func=func)
    config = Config(repeats=3)
    results = run_case(case, config)

    assert len(results) == 3
    assert len(calls) == 3
    assert all(r.output == {"ok": True} for r in results)