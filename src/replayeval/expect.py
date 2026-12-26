"""Expectations: expect(answer).contains(...).judge(...).max_seconds(...)."""

from __future__ import annotations

import json
import re
import time
from typing import Any

from pydantic import TypeAdapter, ValidationError

from replayeval.config import load_config
from replayeval.context import RunContext, get_context
from replayeval.judge import get_judge
from replayeval.models import Check


class Expectation:
    """Checks on one answer.

    During a replayeval run every check is recorded and reported. Elsewhere (for
    example inside pytest) a failing check raises AssertionError.
    """

    def __init__(self, value: Any) -> None:
        self.value = value
        self._context = get_context()
        if self._context is not None:
            self._context.answers.append(value)

    def _record(self, kind: str, passed: bool, detail: str) -> Expectation:
        if self._context is not None:
            self._context.checks.append(Check(kind, passed, detail))
        elif not passed:
            raise AssertionError(f"{kind}: {detail}")
        return self

    def _text(self) -> str:
        if isinstance(self.value, str):
            return self.value
        return json.dumps(self.value, ensure_ascii=False, default=str)

    def contains(self, needle: str, *, ignore_case: bool = False) -> Expectation:
        text = self._text()
        if ignore_case:
            passed = needle.casefold() in text.casefold()
        else:
            passed = needle in text
        return self._record("contains", passed, f"expected {needle!r}")

    def not_contains(self, needle: str, *, ignore_case: bool = False) -> Expectation:
        text = self._text()
        if ignore_case:
            found = needle.casefold() in text.casefold()
        else:
            found = needle in text
        return self._record("not_contains", not found, f"did not expect {needle!r}")

    def matches(self, pattern: str, flags: int = 0) -> Expectation:
        passed = re.search(pattern, self._text(), flags) is not None
        return self._record("matches", passed, f"expected pattern {pattern!r}")

    def equals(self, expected: Any) -> Expectation:
        return self._record("equals", self.value == expected, f"expected {expected!r}")

    def matches_schema(self, schema: Any) -> Expectation:
        """Validate structured output (a JSON string or object) against a type or model."""
        adapter = TypeAdapter(schema)
        try:
            if isinstance(self.value, str):
                adapter.validate_json(self.value)
            else:
                adapter.validate_python(self.value)
        except ValidationError as error:
            return self._record("matches_schema", False, str(error))
        return self._record("matches_schema", True, "")

    def judge(self, criteria: str) -> Expectation:
        """Ask the configured LLM judge whether the answer meets the criteria."""
        context = self._context
        config = context.config if context else load_config()
        started = time.perf_counter()
        try:
            judge = get_judge(config)
            verdict = judge.judge(criteria, self._text(), context.input if context else None)
        finally:
            if context is not None:
                context.judge_seconds += time.perf_counter() - started
        return self._record("judge", verdict.passed, f"{criteria!r}: {verdict.reason}")

    def max_seconds(self, limit: float) -> Expectation:
        """Time since the case started, not counting time spent in the judge."""
        context = self._require_run("max_seconds")
        elapsed = time.perf_counter() - context.started - context.judge_seconds
        return self._record("max_seconds", elapsed <= limit, f"{elapsed:.2f}s, limit {limit}s")

    def max_cost(self, limit: float) -> Expectation:
        """Cost in USD of the calls your application reported with record_usage()."""
        context = self._require_run("max_cost")
        cost = context.cost
        if cost is None:
            return self._record(
                "max_cost", False, "cost unknown: call record_usage() with a priced model"
            )
        return self._record("max_cost", cost <= limit, f"${cost:.6f}, limit ${limit}")

    def _require_run(self, check: str) -> RunContext:
        if self._context is None:
            raise RuntimeError(f"{check}() needs a replayeval run (replayeval run)")
        return self._context


def expect(value: Any) -> Expectation:
    return Expectation(value)
