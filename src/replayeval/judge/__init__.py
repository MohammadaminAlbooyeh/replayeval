"""LLM judges."""

from __future__ import annotations

from replayeval.config import Config
from replayeval.judge.base import BaseJudge, JudgeError, Verdict

__all__ = ["BaseJudge", "JudgeError", "Verdict", "get_judge", "set_judge"]

_override: BaseJudge | None = None
_cache: dict[tuple[str, str | None], BaseJudge] = {}


def set_judge(judge: BaseJudge | None) -> None:
    """Use a custom judge for all judge() checks; None restores the configured one."""
    global _override
    _override = judge


def get_judge(config: Config) -> BaseJudge:
    if _override is not None:
        return _override
    key = (config.judge, config.judge_model)
    if key not in _cache:
        if config.judge == "anthropic":
            from replayeval.judge.anthropic import AnthropicJudge

            _cache[key] = AnthropicJudge(config.judge_model)
        elif config.judge == "openai":
            from replayeval.judge.openai import OpenAIJudge

            _cache[key] = OpenAIJudge(config.judge_model)
        else:
            raise JudgeError(f"Unknown judge {config.judge!r}: use 'anthropic' or 'openai'")
    return _cache[key]
