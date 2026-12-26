"""Load settings from replayeval.toml or [tool.replayeval] in pyproject.toml."""

from __future__ import annotations

import sys
from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import Any

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib


@dataclass
class Config:
    paths: list[str] = field(default_factory=lambda: ["."])
    repeats: int = 1
    concurrency: int = 1
    min_pass_rate: float = 1.0
    judge: str = "anthropic"
    judge_model: str | None = None
    storage_dir: str = ".replayeval"
    mask: bool = True
    timeout: float = 120.0
    retries: int = 2
    auto_track: bool = True
    keep_runs: int = 100
    max_cost_increase: float | None = None
    max_latency_increase: float | None = None
    min_latency_delta: float = 0.5
    prices: dict[str, list[float]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.repeats < 1 or self.concurrency < 1:
            raise ValueError("repeats and concurrency must be at least 1")
        if not 0 < self.min_pass_rate <= 1:
            raise ValueError("min_pass_rate must be above 0 and at most 1")
        if self.timeout < 0 or self.retries < 0 or self.keep_runs < 1:
            raise ValueError("timeout and retries cannot be negative; keep_runs is at least 1")
        limits = (self.max_cost_increase, self.max_latency_increase, self.min_latency_delta)
        if any(v is not None and v < 0 for v in limits):
            raise ValueError("cost and latency limits cannot be negative")


def find_root(start: Path | None = None) -> Path:
    """The project directory: the nearest one with a config, a baseline or .git."""
    start = (start or Path.cwd()).resolve()
    for directory in (start, *start.parents):
        markers = ("replayeval.toml", ".replayeval/baseline.json", ".git")
        if any((directory / m).exists() for m in markers):
            return directory
        project = directory / "pyproject.toml"
        if project.exists() and "[tool.replayeval" in project.read_text(encoding="utf-8"):
            return directory
    return start


def load_config(path: str | None = None) -> Config:
    """Load `path`, or the first config found in the current directory, or the defaults."""
    data: dict[str, Any] = {}
    if path:
        data = tomllib.loads(Path(path).read_text(encoding="utf-8"))
    elif Path("replayeval.toml").exists():
        data = tomllib.loads(Path("replayeval.toml").read_text(encoding="utf-8"))
    elif Path("pyproject.toml").exists():
        project = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf-8"))
        data = project.get("tool", {}).get("replayeval", {})
    unknown = set(data) - {f.name for f in fields(Config)}
    if unknown:
        raise ValueError(f"Unknown replayeval setting(s): {', '.join(sorted(unknown))}")
    return Config(**data)
