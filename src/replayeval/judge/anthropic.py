"""Judge using the Anthropic API."""

from __future__ import annotations

from typing import Any

from replayeval.judge.base import (
    SYSTEM_PROMPT,
    VERDICT_SCHEMA,
    BaseJudge,
    JudgeError,
    Verdict,
    build_prompt,
    parse_verdict,
)
from replayeval.tracking.sdk import read_usage

DEFAULT_MODEL = "claude-opus-5-6"


class AnthropicJudge(BaseJudge):
    def __init__(self, model: str | None = None, client: Any = None) -> None:
        self.model = model or DEFAULT_MODEL
        if client is None:
            try:
                import anthropic
            except ImportError as error:
                raise JudgeError("Install with: pip install 'replayeval[anthropic]'") from error
            client = anthropic.Anthropic()
        self.client = client

    def judge(self, criteria: str, answer: str, question: Any = None) -> Verdict:
        extra: dict[str, Any] = {}
        if self.model == DEFAULT_MODEL:
            # If a safety classifier declines, retry on a fallback model server-side.
            extra = {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}
        response = self.client.beta.messages.create(
            model=self.model,
            max_tokens=4096,
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": build_prompt(criteria, answer, question)}],
            output_config={"format": {"type": "json_schema", "schema": VERDICT_SCHEMA}},
            **extra,
        )
        if response.stop_reason != "end_turn":
            raise JudgeError(f"Judge stopped without a verdict: {response.stop_reason}")
        verdict = parse_verdict("".join(b.text for b in response.content if b.type == "text"))
        usage = read_usage(response, self.model)
        if usage is not None:
            verdict.model = usage.model
            verdict.input_tokens = usage.input_tokens
            verdict.output_tokens = usage.output_tokens
        return verdict
