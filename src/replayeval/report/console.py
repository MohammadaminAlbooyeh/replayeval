"""Console report."""

from __future__ import annotations

from typing import Any

from rich.console import Console
from rich.markup import escape
from rich.table import Table

_STYLES = {"regressed": "bold red", "failing": "red", "removed": "red", "degraded": "yellow"}


def format_cost(cost: float | None) -> str:
    return "-" if cost is None else f"${cost:.5f}"


def print_report(rows: list[dict[str, Any]], console: Console | None = None) -> None:
    console = console or Console()
    table = Table()
    for column in ("case", "status", "pass rate", "seconds", "cost", "answer"):
        table.add_column(column, overflow="fold")
    for row in rows:
        now, before = row["now"], row["before"]
        rate = "-" if now is None else f"{now['pass_rate']:.0%}"
        seconds = "-" if now is None else f"{now['seconds']:.2f}"
        if now and before:
            rate = f"{before['pass_rate']:.0%} → {rate}"
            seconds = f"{before['seconds']:.2f} → {seconds}"
        table.add_row(
            escape(row["name"]),
            row["status"],
            rate,
            seconds,
            format_cost(now["cost"] if now else None),
            "changed" if row["answer_changed"] else "",
            style=_STYLES.get(row["status"]),
        )
    console.print(table)
    for row in rows:
        if row["now"] and not row["now"]["passed"]:
            console.print(f"\n[bold]{escape(row['name'])}[/bold]")
            for failure in row["now"]["failures"]:
                console.print(f"  - {escape(failure)}")
