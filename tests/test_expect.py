"""Tests for expectations and judges."""

import json
from types import SimpleNamespace

import pytest
from pydantic import BaseModel

from replayeval import expect, set_judge
from replayeval.judge import BaseJudge, JudgeError, Verdict
from replayeval.judge.anthropic import AnthropicJudge
from replayeval.judge.openai import OpenAIJudge


class Order(BaseModel):
    id: int


def test_checks_chain_and_raise_outside_a_run():
    expect("Refunds within 14 days").contains("14").matches(r"\d+ days").not_contains("free")
    expect('{"id": 1}').matches_schema(Order)
    with pytest.raises(AssertionError, match="contains"):
        expect("hello").contains("bye")
    with pytest.raises(AssertionError, match="matches_schema"):
        expect("not json").matches_schema(Order)


def test_custom_judge():
    class Never(BaseJudge):
        def judge(self, criteria, answer, question=None):
            return Verdict(False, "rude")

    set_judge(Never())
    with pytest.raises(AssertionError, match="rude"):
        expect("x").judge("polite")


def anthropic_client(stop_reason, text, seen):
    def create(**kwargs):
        seen.update(kwargs)
        block = SimpleNamespace(type="text", text=text)
        return SimpleNamespace(stop_reason=stop_reason, content=[block])

    return SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(create=create)))


def test_anthropic_judge():
    seen: dict = {}
    reply = json.dumps({"passed": True, "reason": "fine"})
    judge = AnthropicJudge(client=anthropic_client("end_turn", reply, seen))
    assert judge.judge("polite", "hi") == Verdict(True, "fine")
    assert seen["model"] == "claude-opus-5-6"


@pytest.mark.parametrize(
    "stop_reason, text",
    [("refusal", ""), ("end_turn", "yes"), ("end_turn", '{"passed": "false", "reason": ""}')],
)
def test_unusable_verdict_never_passes(stop_reason, text):
    judge = AnthropicJudge(client=anthropic_client(stop_reason, text, {}))
    with pytest.raises(JudgeError):
        judge.judge("polite", "hi")


def test_openai_judge():
    reply = SimpleNamespace(status="completed", output_text='{"passed": false, "reason": "no"}')
    client = SimpleNamespace(responses=SimpleNamespace(create=lambda **kwargs: reply))
    assert OpenAIJudge(client=client).judge("polite", "hi") == Verdict(False, "no")
