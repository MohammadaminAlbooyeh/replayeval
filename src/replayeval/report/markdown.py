"""Markdown report for pull requests."""

from __future__ import annotations

from typing import Any

from replayeval.compare import BLOCKING
from replayeval.report.console import format_cost, judge_line


def _cell(text: str) -> str:
    """Neutralize text that could break the table or notify people on a pull request."""
    text = text.replace("\n", " ").replace("|", "\\|").replace("<", "&lt;")
    return text.replace("@", "@\u200b")


def generate_markdown_report(rows: list[dict[str, Any]]) -> str:
    blocking = [r for r in rows if r["status"] in BLOCKING]
    verdict = f"❌ {len(blocking)} blocking" if blocking else "✅ passed"
    lines = [
        "## replayeval report",
        "",
        f"**{verdict}** ({len(rows)} cases)",
        "",
        "| case | status | pass rate | seconds | cost | answer |",
        "|---|---|---|---|---|---|",
    ]
    for row in rows:
        now = row["now"]
        lines.append(
            "| {} | {} | {} | {} | {} | {} |".format(
                _cell(row["name"]),
                row["status"],
                "-" if now is None else f"{now['pass_rate']:.0%}",
                "-" if now is None else f"{now['seconds']:.2f}",
                format_cost(now["cost"] if now else None),
                "changed" if row["answer_changed"] else "",
            )
        )
    if line := judge_line(rows):
        lines += ["", line]
    for row in rows:
        if row["now"] and not row["now"]["passed"]:
            lines += ["", f"**{_cell(row['name'])}**"]
            lines += [f"- {_cell(f)}" for f in row["now"]["failures"]]
        if row["limits"]:
            lines += ["", f"**{_cell(row['name'])}**"]
            lines += [f"- {_cell(reason)}" for reason in row["limits"]]
    return "\n".join(lines) + "\n"
