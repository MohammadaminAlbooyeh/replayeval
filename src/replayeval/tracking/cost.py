"""Cost calculation."""

from __future__ import annotations


def calculate_cost(tokens: int, rate_per_1k: float = 0.002) -> float:
    """Calculate cost from token count and a per-1k rate."""
    return (tokens / 1000) * rate_per_1k