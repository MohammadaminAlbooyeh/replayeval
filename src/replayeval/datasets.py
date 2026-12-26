"""Test cases from JSON, JSONL or CSV files."""

from __future__ import annotations

import csv
import inspect
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from replayeval.case import case


def resolve(path: str, func: Callable[..., Any] | None = None) -> Path:
    """Find a data file from the working directory or next to the evaluation file."""
    candidate = Path(path)
    if not candidate.exists() and func is not None:
        candidate = Path(inspect.getfile(func)).parent / path
    if not candidate.exists():
        raise FileNotFoundError(f"No such data file: {path}")
    return candidate


def load_dataset(path: str | Path) -> list[Any]:
    """A JSON list, JSON Lines, or a CSV file with a header row (one dict per row)."""
    source = Path(path)
    suffix = source.suffix.lower()
    text = source.read_text(encoding="utf-8-sig")
    if suffix == ".csv":
        with source.open(encoding="utf-8-sig", newline="") as handle:
            return list(csv.DictReader(handle))
    if suffix == ".jsonl":
        return [json.loads(line) for line in text.splitlines() if line.strip()]
    if suffix == ".json":
        data = json.loads(text)
        if not isinstance(data, list):
            raise ValueError(f"{path} must contain a JSON list")
        return data
    raise ValueError(f"Unsupported dataset type {suffix!r}: use .json, .jsonl or .csv")


def cases_from_dataset(
    path: str,
    func: Callable[[Any], Any],
    *,
    input_key: str | None = None,
    **options: Any,
) -> int:
    """Register one case per row, calling func(row) or func(row[input_key]).

    A row's "id" names its case. Other keyword arguments are passed to case().
    """
    source = resolve(path, func)
    rows = load_dataset(source)
    for row in rows:
        value = row if input_key is None else row[input_key]
        row_id = row.get("id") if isinstance(row, dict) else None
        name = f"{source.stem}::{func.__name__}::{row_id}" if row_id not in (None, "") else None
        case(value, name=name, **options)(func)
    return len(rows)
