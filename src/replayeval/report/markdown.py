"""Markdown PR report generation."""

from __future__ import annotations


def generate_markdown_report(results: dict) -> str:
    """Generate a markdown report string from results."""
    lines = ["# ReplayEval Report", ""]
    for name, result in results.items():
        lines.append(f"- **{name}**: {result}")
    return "\n".join(lines)