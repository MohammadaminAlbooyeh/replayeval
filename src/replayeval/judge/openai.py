"""Judge using the OpenAI API."""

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

DEFAULT_MODEL = "gpt-6.3-astra"


class OpenAIJudge(BaseJudge):
    def __init__(self, model: str | None = None, client: Any = None) -> None:
        self.model = model or DEFAULT_MODEL
        if client is None:
            try:
                import openai
            except ImportError as error:
                raise JudgeError("Install with: pip install 'replayeval[openai]'") from error
            client = openai.OpenAI()
        self.client = client

    def judge(self, criteria: str, answer: str, question: Any = None) -> Verdict:
        response = self.client.responses.create(
            model=self.model,
            instructions=SYSTEM_PROMPT,
            input=build_prompt(criteria, answer, question),
            text={
                "format": {
                    "type": "json_schema",
                    "name": "verdict",
                    "schema": VERDICT_SCHEMA,
                    "strict": True,
                }
            },
        )
        if response.status != "completed":
            raise JudgeError(f"Judge stopped without a verdict: {response.status}")
        verdict = parse_verdict(response.output_text)
        usage = read_usage(response, self.model)
        if usage is not None:
            verdict.model = usage.model
            verdict.input_tokens = usage.input_tokens
            verdict.output_tokens = usage.output_tokens
        return verdict
