"""Judge interface."""

from __future__ import annotations

from abc import ABC, abstractmethod


class BaseJudge(ABC):
    """Abstract interface for LLM judges."""

    @abstractmethod
    def judge(self, prompt: str, completion: str) -> bool:
        """Return True if the completion passes the judge's criteria."""
        raise NotImplementedError