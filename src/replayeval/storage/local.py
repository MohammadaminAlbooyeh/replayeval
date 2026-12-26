"""Save runs and the baseline under .replayeval/.

baseline.json is meant to be committed so that CI can compare against it;
runs/ and recordings/ are ignored by the .gitignore written here.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def ensure_storage(base_dir: str) -> Path:
    base = Path(base_dir)
    base.mkdir(parents=True, exist_ok=True)
    ignore = base / ".gitignore"
    if not ignore.exists():
        ignore.write_text("runs/\nrecordings/\n", encoding="utf-8")
    return base


def _write(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    text = json.dumps(data, indent=2, sort_keys=True, ensure_ascii=False, default=str)
    temporary.write_text(text + "\n", encoding="utf-8")
    temporary.replace(path)


def save_run(data: dict[str, Any], base_dir: str, keep: int = 100) -> Path:
    now = datetime.now(timezone.utc)
    path = ensure_storage(base_dir) / "runs" / f"{now.strftime('%Y%m%dT%H%M%S%fZ')}.json"
    _write(path, {**data, "created": now.isoformat(timespec="seconds")})
    for old in sorted(path.parent.glob("*.json"))[:-keep]:
        old.unlink()
    return path


def load_history(base_dir: str, limit: int = 20) -> list[dict[str, Any]]:
    """Saved runs, newest first."""
    files = sorted((Path(base_dir) / "runs").glob("*.json"), reverse=True)[:limit]
    return [json.loads(f.read_text(encoding="utf-8")) for f in files]


def save_baseline(data: dict[str, Any], base_dir: str) -> Path:
    path = ensure_storage(base_dir) / "baseline.json"
    _write(path, data)
    return path


def load_baseline(base_dir: str) -> dict[str, Any] | None:
    path = Path(base_dir) / "baseline.json"
    if not path.exists():
        return None
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data
