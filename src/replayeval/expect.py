"""Expectations: expect(answer).contains(...).judge(...).max_seconds(...)."""

from __future__ import annotations

import difflib
import json
import re
import time
from typing import Any

from pydantic import TypeAdapter, ValidationError

from replayeval.config import load_config
from replayeval.context import RunContext, get_context, price
from replayeval.judge import get_judge
from replayeval.models import Check
from replayeval.replay.masking import mask_text
from replayeval.tracking.sdk import suppressed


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
        question = context.input if context else None
        started = time.perf_counter()
        try:
            judge = get_judge(config)
            with suppressed():  # judge calls are not the application's cost
                verdict = judge.judge(criteria, self._text(), question)
        finally:
            if context is not None:
                context.judge_seconds += time.perf_counter() - started
        if context is not None:
            used = verdict.input_tokens or verdict.output_tokens
            context.judge_costs.append(
                price(verdict.model, verdict.input_tokens, verdict.output_tokens, config.prices)
                if used
                else None
            )
        return self._record("judge", verdict.passed, f"{criteria!r}: {verdict.reason}")

    def _baseline_answers(self, check: str) -> list[str]:
        context = self._require_run(check)
        return [a if isinstance(a, str) else json.dumps(a) for a in context.reference]

    def similar_to_baseline(self, min_ratio: float = 0.8) -> Expectation:
        """Word overlap with the baseline answer (0 to 1). Measures wording, not meaning."""
        references = self._baseline_answers("similar_to_baseline")
        if not references:
            return self._record("similar_to_baseline", True, "no baseline answer yet")
        context = self._require_run("similar_to_baseline")
        text = self._text()
        if context.config.mask:
            text = mask_text(text)  # the stored answers are masked
        ratio = max(
            difflib.SequenceMatcher(None, text.split(), r.split(), autojunk=False).ratio()
            for r in references
        )
        return self._record(
            "similar_to_baseline", ratio >= min_ratio, f"{ratio:.2f}, minimum {min_ratio}"
        )

    def same_meaning_as_baseline(self) -> Expectation:
        """Ask the judge whether the answer says the same as the baseline answer."""
        references = self._baseline_answers("same_meaning_as_baseline")
        if not references:
            return self._record("same_meaning_as_baseline", True, "no baseline answer yet")
        return self.judge(
            "Gives the same information as this reference answer, with nothing important "
            f"added, missing or contradicted: {references[0]!r}"
        )

    def retrieved(self, *document_ids: str) -> Expectation:
        """Every listed document was retrieved (see record_retrieval)."""
        got = self._require_run("retrieved").retrieved
        missing = [d for d in document_ids if d not in got]
        return self._record("retrieved", not missing, f"missing {missing}, got {got}")

    def retrieved_only(self, *document_ids: str) -> Expectation:
        """Something was retrieved, and nothing outside the listed documents."""
        context = self._require_run("retrieved_only")
        extra = [d for d in context.retrieved if d not in document_ids]
        passed = bool(context.retrieved) and not extra and not context.lost_records
        return self._record(
            "retrieved_only", passed, f"unexpected {extra}, got {context.retrieved}"
        )

    def called_tool(self, name: str, arguments: dict[str, Any] | None = None) -> Expectation:
        """The tool ran, with at least these arguments (see record_tool_call)."""
        calls = self._require_run("called_tool").tool_calls
        wanted = arguments or {}
        passed = any(
            c["name"] == name
            and all(k in c["arguments"] and c["arguments"][k] == v for k, v in wanted.items())
            for c in calls
        )
        return self._record("called_tool", passed, f"expected {name} {wanted}, got {calls}")

    def not_called_tool(self, name: str) -> Expectation:
        context = self._require_run("not_called_tool")
        names = [c["name"] for c in context.tool_calls]
        passed = name not in names and not context.lost_records
        return self._record("not_called_tool", passed, f"did not expect {name}, got {names}")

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
