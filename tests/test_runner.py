"""Tests for the runner."""

import pytest

from replayeval import case, current_model, expect, record_usage
from replayeval.case import list_cases
from replayeval.config import Config
from replayeval.runner import run_all, run_case, summarize


def only_result(**config):
    cases = list_cases()
    return run_case(next(iter(cases.values())), Config(**config))[0]


def test_input_is_passed_and_answer_recorded():
    @case("hello")
    def check(question):
        expect(question.upper()).contains("HELLO")

    result = only_result()
    assert result.passed and result.output == "HELLO"


def test_case_without_checks_does_not_pass():
    @case()
    def check():
        return "anything"

    assert not only_result().passed


def test_error_is_reported_not_raised():
    @case()
    def check():
        raise RuntimeError("boom")

    result = only_result()
    assert result.error == "RuntimeError: boom" and not result.passed


def test_async_case():
    @case("x")
    async def check(value):
        expect(value).equals("x")

    assert only_result().passed


def test_repeats_give_pass_rate():
    answers = iter(["yes", "no", "yes", "yes"])

    @case(repeats=4, min_pass_rate=0.75)
    def check():
        expect(next(answers)).contains("yes")

    cases, config = list_cases(), Config(concurrency=1)
    (summary,) = summarize(cases, run_all(cases, config), config).values()
    assert summary["pass_rate"] == 0.75 and summary["passed"]


def test_cost_and_model_under_concurrency():
    @case(repeats=8)
    def check():
        record_usage(current_model(), 1_000_000, 0)
        expect("ok").max_cost(2.5)

    cases = list_cases()
    (runs,) = run_all(cases, Config(concurrency=4), model="claude-sonnet-5-6").values()
    assert [r.cost for r in runs] == [2.0] * 8 and all(r.passed for r in runs)


def test_unknown_cost_fails_max_cost():
    @case()
    def check():
        record_usage("unpriced", 1, 1)
        expect("ok").max_cost(100)

    assert not only_result().passed


def test_model_nobody_reads_is_an_error():
    @case()
    def check():
        expect("a").contains("a")

    with pytest.raises(RuntimeError, match="no effect"):
        run_all(list_cases(), Config(), model="m")


def test_duplicate_names_are_rejected():
    def check(question):
        pass

    case("a")(check)
    case("b")(check)
    with pytest.raises(ValueError, match="Duplicate"):
        case("a")(check)
