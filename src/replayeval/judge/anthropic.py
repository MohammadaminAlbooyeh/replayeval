"""Anthropic-backed judge implementation."""

from __future__ import annotations

from replayeval.judge.base import BaseJudge


class AnthropicJudge(BaseJudge):
    """Judge using Anthropic's API."""

    def __init__(self, model: str = "claude-3-opus-20240229", api_key: str | None = None):
        self.model = model
        self.api_key = api_key

    def judge(self, prompt: str, completion: str) -> bool:
        """Judge a completion via Anthropic."""
        # Placeholder: integrate with anthropic client
        return True