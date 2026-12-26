"""Token usage tracking."""

from __future__ import annotations


def count_tokens(text: str) -> int:
    """Rough token count approximation."""
    return len(text.split())