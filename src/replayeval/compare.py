"""Compare runs against a baseline."""

from __future__ import annotations


def compare(current: dict, baseline: dict) -> dict:
    """Compare current results to baseline and return a diff summary."""
    return {"passed": current == baseline, "current": current, "baseline": baseline}