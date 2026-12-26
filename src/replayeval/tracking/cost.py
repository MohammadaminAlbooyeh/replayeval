"""Cost calculation."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

# USD per million tokens (input, output). Claude list prices as of December 2026.
# Prices change: override or add models under [prices] in replayeval.toml.
DEFAULT_PRICES: dict[str, tuple[float, float]] = {
    "claude-fable-5-2": (8.0, 40.0),
    "claude-opus-5-6": (4.0, 20.0),
    "claude-sonnet-5-6": (2.0, 10.0),
    "claude-haiku-4-5": (1.0, 5.0),
}


def calculate_cost(
    model: str,
    input_tokens: int,
    output_tokens: int,
    prices: Mapping[str, Sequence[float]] | None = None,
) -> float | None:
    """Return the cost in USD, or None when the model has no known price."""
    price = {**DEFAULT_PRICES, **(prices or {})}.get(model)
    if price is None:
        return None
    return (input_tokens * price[0] + output_tokens * price[1]) / 1_000_000
