"""Turn recordings into test cases."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from replayeval.case import case
from replayeval.datasets import resolve


@dataclass
class Recording:
    id: str
    method: str
    path: str
    query: dict[str, Any]
    body: Any
    status: int
    response: Any

    @property
    def input(self) -> Any:
        """The request body, or the query parameters for requests without one."""
        return self.body if self.body is not None else self.query


def load_recordings(path: str) -> list[Recording]:
    """Load a .jsonl file, or every .jsonl file in a directory."""
    source = Path(path)
    if not source.exists():
        raise FileNotFoundError(f"No recordings at {path}")
    files = sorted(source.glob("*.jsonl")) if source.is_dir() else [source]
    return [
        Recording(**json.loads(line))
        for file in files
        for line in file.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def cases_from_recordings(path: str, func: Callable[[Any], Any]) -> int:
    """Register one case per recording, calling func(recording.input).

    Successful and server-error requests are used; rejected ones (4xx) are not.
    """
    source = str(resolve(path, func))
    recordings = [r for r in load_recordings(source) if 200 <= r.status < 300 or r.status >= 500]
    for recording in recordings:
        case(recording.input, name=f"replay::{recording.path}::{recording.id}")(func)
    return len(recordings)
