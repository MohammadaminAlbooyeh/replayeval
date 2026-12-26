"""Token usage."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Usage:
    """One LLM call. cost is None when it cannot be known."""

    model: str
    input_tokens: int
    output_tokens: int
    cost: float | None
    auto: bool = False
    matched: bool = False

    @property
    def unknown(self) -> bool:
        return self.auto and not self.input_tokens and not self.output_tokens and self.cost is None


def add_usage(entries: list[Usage], new: Usage) -> None:
    """Add a call, counting it once if the app reported it and it was also tracked."""
    for index, old in enumerate(entries):
        if old.auto == new.auto or old.matched:
            continue
        same = (old.input_tokens, old.output_tokens) == (new.input_tokens, new.output_tokens)
        if same or old.unknown or new.unknown:
            # Keep what the application said; it knows more than the tracker.
            keep = old if new.auto else new
            keep.matched = True
            entries[index] = keep
            return
    entries.append(new)
