"""OpenAI-backed judge implementation."""

from __future__ import annotations

from replayeval.judge.base import BaseJudge


class OpenAIAJudge(BaseJudge):
    """Judge using OpenAI's API."""

    def __init__(self, model: str = "gpt-4", api_key: str | None = None):
        self.model = model
        self.api_key = api_key

    def judge(self, prompt: str, completion: str) -> bool:
        """Judge a completion via OpenAI."""
        # Placeholder: integrate with openai client
        return True