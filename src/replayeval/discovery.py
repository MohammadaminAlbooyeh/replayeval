"""Find evaluation files and load their cases."""

from __future__ import annotations

import hashlib
import importlib.util
import os
import sys
from pathlib import Path

from replayeval.case import clear_cases, list_cases
from replayeval.models import Case

_SKIP = {"venv", "env", "node_modules", "build", "dist", "site-packages", "__pycache__"}


def discover_eval_files(paths: list[str], pattern: str = "eval_*.py") -> list[Path]:
    """Explicit files are taken as given; directories are searched for `pattern`."""
    found: set[Path] = set()
    for entry in paths:
        root = Path(entry)
        if root.is_file():
            found.add(root.resolve())
            continue
        if not root.is_dir():
            raise FileNotFoundError(f"No such file or directory: {entry}")
        for directory, subdirs, files in os.walk(root):
            subdirs[:] = [d for d in subdirs if d not in _SKIP and not d.startswith(".")]
            found.update(Path(directory, f).resolve() for f in files if Path(f).match(pattern))
    return sorted(found)


def load_cases(paths: list[str]) -> dict[str, Case]:
    """Import every evaluation file and return the cases they register."""
    clear_cases()
    for file in discover_eval_files(paths):
        for directory in (str(file.parent), os.getcwd()):
            if directory not in sys.path:
                sys.path.insert(0, directory)
        module_name = f"replayeval_eval_{hashlib.sha1(str(file).encode()).hexdigest()[:10]}"
        spec = importlib.util.spec_from_file_location(module_name, file)
        if spec is None or spec.loader is None:
            raise ImportError(f"Cannot import {file}")
        module = importlib.util.module_from_spec(spec)
        sys.modules[module_name] = module
        # No bytecode cache: after a quick same-size edit Python would run the old code.
        previous, sys.dont_write_bytecode = sys.dont_write_bytecode, True
        try:
            spec.loader.exec_module(module)
        finally:
            sys.dont_write_bytecode = previous
    return list_cases()
