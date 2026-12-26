"""Find test files and registered cases."""

from __future__ import annotations

from pathlib import Path
from typing import List


def discover_test_files(root: str = ".", pattern: str = "test_*.py") -> List[Path]:
    """Recursively find test files matching the given pattern."""
    return list(Path(root).rglob(pattern))