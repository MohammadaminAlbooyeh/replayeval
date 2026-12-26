"""Save runs in .replayeval/."""

from __future__ import annotations

import json
from pathlib import Path


def save_run(run_id: str, data: dict, base_dir: str = ".replayeval/runs") -> None:
    """Persist a run result as JSON."""
    dir_path = Path(base_dir)
    dir_path.mkdir(parents=True, exist_ok=True)
    with (dir_path / f"{run_id}.json").open("w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def load_run(run_id: str, base_dir: str = ".replayeval/runs") -> dict | None:
    """Load a previously saved run."""
    path = Path(base_dir) / f"{run_id}.json"
    if not path.exists():
        return None
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)