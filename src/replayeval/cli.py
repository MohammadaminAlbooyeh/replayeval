"""CLI commands: init, run, baseline, models."""

from __future__ import annotations

import fnmatch
from pathlib import Path
from typing import Annotated, Any, Optional

import typer
from rich.console import Console
from rich.markup import escape
from rich.table import Table

from replayeval.compare import compare, is_blocking
from replayeval.config import Config, load_config
from replayeval.discovery import load_cases
from replayeval.replay.masking import mask_data
from replayeval.report.console import format_cost, print_report
from replayeval.report.markdown import generate_markdown_report
from replayeval.runner import run_all, summarize
from replayeval.storage.local import ensure_storage, load_baseline, save_baseline, save_run

app = typer.Typer(
    help="Regression testing for LLM-powered Python applications.", no_args_is_help=True
)

# Exit codes: 0 passed, 1 failures or regressions, 2 could not run.

Paths = Annotated[Optional[list[str]], typer.Argument(help="Files or directories.")]
Filter = Annotated[Optional[str], typer.Option("-k", help="Only cases containing this text.")]
Repeats = Annotated[Optional[int], typer.Option(min=1, help="Runs per case.")]
Concurrency = Annotated[Optional[int], typer.Option(min=1, help="Parallel runs.")]
Model = Annotated[Optional[str], typer.Option(help="Model returned by current_model().")]

_EXAMPLE = """from replayeval import case, expect


def chatbot(question: str) -> str:  # replace with an import of your application
    return "You can request a refund within 14 days."


@case("What is the refund period?")
def test_refund(question):
    answer = chatbot(question)
    expect(answer).contains("14").max_seconds(5)
    # Needs an API key: expect(answer).judge("Polite, and makes no extra promises")
"""


def _fail(message: str) -> typer.Exit:
    typer.echo(f"Error: {message}", err=True)
    return typer.Exit(2)


def _settings(repeats: int | None, concurrency: int | None) -> Config:
    config = load_config()
    config.repeats = repeats or config.repeats
    config.concurrency = concurrency or config.concurrency
    return config


def _execute(
    config: Config, paths: list[str] | None, keyword: str | None, model: str | None
) -> dict[str, Any]:
    cases = load_cases(paths or config.paths)
    if keyword:
        cases = {n: c for n, c in cases.items() if keyword in n or fnmatch.fnmatch(n, keyword)}
    if not cases:
        raise RuntimeError("no cases found. Define them with @case in files named eval_*.py")
    summary = summarize(cases, run_all(cases, config, model), config)
    if config.mask:
        for item in summary.values():
            for key in ("input", "answers", "failures"):
                item[key] = mask_data(item[key])
    return summary


@app.command()
def init() -> None:
    """Create replayeval.toml, an example evaluation and the storage folder."""
    files = {
        "replayeval.toml": 'repeats = 1\nconcurrency = 1\njudge = "anthropic"\n',
        "eval_example.py": _EXAMPLE,
    }
    for name, content in files.items():
        if Path(name).exists():
            typer.echo(f"kept    {name}")
        else:
            Path(name).write_text(content, encoding="utf-8")
            typer.echo(f"created {name}")
    ensure_storage(load_config().storage_dir)


@app.command()
def baseline(
    paths: Paths = None,
    repeats: Repeats = None,
    concurrency: Concurrency = None,
    model: Model = None,
) -> None:
    """Save the current behaviour as the baseline."""
    try:
        config = _settings(repeats, concurrency)
        summary = _execute(config, paths, None, model)
    except Exception as error:
        raise _fail(f"{type(error).__name__}: {error}") from error
    print_report(compare(summary, None))
    if any(item["errors"] for item in summary.values()):
        raise _fail("some cases raised errors, so the baseline was not saved")
    path = save_baseline({"model": model, "cases": summary}, config.storage_dir)
    failing = sum(not item["passed"] for item in summary.values())
    typer.echo(f"Baseline saved to {path} ({len(summary)} cases, {failing} failing).")


@app.command()
def run(
    paths: Paths = None,
    keyword: Filter = None,
    repeats: Repeats = None,
    concurrency: Concurrency = None,
    model: Model = None,
    markdown: Annotated[Optional[Path], typer.Option(help="Also write a Markdown report.")] = None,
) -> None:
    """Run the cases and compare them with the baseline."""
    try:
        config = _settings(repeats, concurrency)
        summary = _execute(config, paths, keyword, model)
        stored = load_baseline(config.storage_dir)
        before = stored["cases"] if stored else None
        if before is not None and (keyword or paths):
            # A partial run says nothing about the cases that were not selected.
            before = {n: v for n, v in before.items() if n in summary}
        rows = compare(summary, before)
        save_run({"model": model, "cases": summary}, config.storage_dir)
        if markdown:
            markdown.write_text(generate_markdown_report(rows), encoding="utf-8")
    except Exception as error:
        raise _fail(f"{type(error).__name__}: {error}") from error
    print_report(rows)
    if stored is None:
        typer.echo("No baseline yet: run `replayeval baseline` to create one.")
    if is_blocking(rows):
        raise typer.Exit(1)


@app.command()
def models(
    names: Annotated[list[str], typer.Argument(help="Model IDs to compare.")],
    repeats: Repeats = None,
    concurrency: Concurrency = None,
) -> None:
    """Run the same cases with several models."""
    table = Table("model", "cases passed", "pass rate", "median seconds", "cost per case")
    try:
        config = _settings(repeats, concurrency)
        for name in names:
            items = list(_execute(config, None, None, name).values())
            costs = [i["cost"] for i in items if i["cost"] is not None]
            seconds = sorted(i["seconds"] for i in items)
            table.add_row(
                escape(name),
                f"{sum(i['passed'] for i in items)}/{len(items)}",
                f"{sum(i['pass_rate'] for i in items) / len(items):.0%}",
                f"{seconds[len(seconds) // 2]:.2f}",
                format_cost(sum(costs) / len(costs) if len(costs) == len(items) else None),
            )
    except Exception as error:
        raise _fail(f"{type(error).__name__}: {error}") from error
    Console().print(table)


def main() -> None:
    app()


if __name__ == "__main__":
    main()
