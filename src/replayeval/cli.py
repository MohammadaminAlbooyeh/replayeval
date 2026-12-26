"""CLI commands: init, run, baseline, models, history."""

from __future__ import annotations

import fnmatch
import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Annotated, Any, Optional

import typer
from rich.console import Console
from rich.markup import escape
from rich.table import Table

from replayeval.compare import compare, is_blocking
from replayeval.config import Config, find_root, load_config
from replayeval.discovery import load_cases
from replayeval.replay.masking import mask_data
from replayeval.report.console import format_cost, print_report
from replayeval.report.html import generate_html_report, history_row
from replayeval.report.markdown import generate_markdown_report
from replayeval.runner import run_all, summarize
from replayeval.storage.local import (
    ensure_storage,
    load_baseline,
    load_history,
    save_baseline,
    save_run,
)
from replayeval.tracking.sdk import tracking

app = typer.Typer(
    help="Regression testing for LLM-powered Python applications.", no_args_is_help=True
)

# Exit codes: 0 passed, 1 failures or regressions, 2 could not run.

Paths = Annotated[Optional[list[str]], typer.Argument(help="Files or directories.")]
Filter = Annotated[Optional[str], typer.Option("-k", help="Only cases containing this text.")]
Repeats = Annotated[Optional[int], typer.Option(min=1, help="Runs per case.")]
Concurrency = Annotated[Optional[int], typer.Option(min=1, help="Parallel runs.")]
Model = Annotated[Optional[str], typer.Option(help="Model returned by current_model().")]
Output = Annotated[Optional[Path], typer.Option(help="Also write a report to this file.")]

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


@contextmanager
def _project(paths: list[str] | None) -> Iterator[list[str] | None]:
    """Work from the project root, so results do not depend on where you run from."""
    selected = [str(Path(p).resolve()) for p in paths] if paths else None
    previous = Path.cwd()
    os.chdir(find_root())
    try:
        yield selected
    finally:
        os.chdir(previous)


def _settings(repeats: int | None, concurrency: int | None) -> Config:
    config = load_config()
    config.repeats = repeats or config.repeats
    config.concurrency = concurrency or config.concurrency
    return config


def _in_scope(
    stored: dict[str, Any], paths: list[str] | None, keyword: str | None
) -> dict[str, Any]:
    """The stored cases that this selection covers, including ones since deleted."""

    def selected(name: str, item: dict[str, Any]) -> bool:
        if keyword and not _matches(name, keyword):
            return False
        if not paths:
            return True
        file = Path(item.get("file", "")).resolve()
        return any(file.is_relative_to(path) for path in paths)

    return {n: v for n, v in stored.items() if selected(n, v)}


def _matches(name: str, keyword: str) -> bool:
    return keyword in name or fnmatch.fnmatch(name, keyword)


def _execute(
    config: Config,
    paths: list[str] | None,
    keyword: str | None,
    model: str | None,
    references: dict[str, Any] | None = None,
) -> dict[str, Any]:
    with tracking(config.auto_track):  # also covers clients created while importing
        cases = load_cases(paths or config.paths)
        if keyword:
            cases = {n: c for n, c in cases.items() if _matches(n, keyword)}
        if not cases:
            raise RuntimeError("no cases found. Define them with @case in files named eval_*.py")
        answers = {n: v["answers"] for n, v in (references or {}).items()}
        summary = summarize(cases, run_all(cases, config, model, answers), config)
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
    """Save the current behaviour as the baseline. With paths, only those cases change."""
    try:
        with _project(paths) as selected:
            config = _settings(repeats, concurrency)
            summary = _execute(config, selected, None, model)
            print_report(compare(summary, None))
            if any(v["errors"] and not v["known_failure"] for v in summary.values()):
                raise RuntimeError("some cases raised errors, so the baseline was not saved")
            cases = dict(summary)
            stored = load_baseline(config.storage_dir)
            if selected and stored:
                replaced = _in_scope(stored["cases"], selected, None)
                kept = {n: v for n, v in stored["cases"].items() if n not in replaced}
                cases = {**kept, **summary}
            path = save_baseline({"model": model, "cases": cases}, config.storage_dir).resolve()
    except Exception as error:
        raise _fail(f"{type(error).__name__}: {error}") from error
    failing = sum(not item["passed"] for item in cases.values())
    typer.echo(f"Baseline saved to {path} ({len(cases)} cases, {failing} failing).")


@app.command()
def run(
    paths: Paths = None,
    keyword: Filter = None,
    repeats: Repeats = None,
    concurrency: Concurrency = None,
    model: Model = None,
    markdown: Output = None,
    html: Output = None,
) -> None:
    """Run the cases and compare them with the baseline."""
    markdown = markdown.resolve() if markdown else None
    html = html.resolve() if html else None
    try:
        with _project(paths) as selected:
            config = _settings(repeats, concurrency)
            stored = load_baseline(config.storage_dir)
            before = stored["cases"] if stored else None
            summary = _execute(config, selected, keyword, model, before)
            if before is not None:
                before = _in_scope(before, selected, keyword)
            rows = compare(summary, before, config)
            save_run({"model": model, "cases": summary}, config.storage_dir, config.keep_runs)
            if markdown:
                markdown.write_text(generate_markdown_report(rows), encoding="utf-8")
            if html:
                past = load_history(config.storage_dir)
                html.write_text(generate_html_report(rows, past), encoding="utf-8")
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
        with _project(None):
            config = _settings(repeats, concurrency)
            stored = load_baseline(config.storage_dir)
            for name in names:
                references = stored["cases"] if stored else None
                items = list(_execute(config, None, None, name, references).values())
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


@app.command()
def history(limit: Annotated[int, typer.Option(min=1, help="Runs to show.")] = 20) -> None:
    """List saved runs, newest first."""
    try:
        with _project(None):
            runs = load_history(load_config().storage_dir, limit)
    except Exception as error:
        raise _fail(f"{type(error).__name__}: {error}") from error
    table = Table("time (UTC)", "model", "cases passed", "cost per case")
    for run_data in runs:
        table.add_row(*(escape(c) for c in history_row(run_data)))
    Console().print(table)


def main() -> None:
    app()


if __name__ == "__main__":
    main()
