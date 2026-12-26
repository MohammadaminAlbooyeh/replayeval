"""Load settings for replayeval."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Config:
    repeats: int = 1
    concurrency: int = 1
    baseline_dir: str = ".replayeval/baselines"
    storage_dir: str = ".replayeval/runs"


def load_config(path: str | None = None) -> Config:
    """Load configuration from a file or return defaults."""
    return Config()