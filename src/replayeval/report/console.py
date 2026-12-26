"""Console report formatting."""

from __future__ import annotations


def print_report(results: dict) -> None:
    """Print results to the console."""
    for name, result in results.items():
        print(f"{name}: {result}")