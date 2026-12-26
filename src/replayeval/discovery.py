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


# Folders of evaluation files loaded so far in this process.
_loaded_directories: set[Path] = set()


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


def _forget_shadowed(directory: Path, other_directories: set[Path]) -> None:
    """Unload modules from another evaluation folder that share a name with ours.

    Without this, the second folder's `from app import ...` would get the first
    folder's app.py from sys.modules.
    """
    local = {p.stem for p in directory.glob("*.py")}
    local |= {p.name for p in directory.iterdir() if p.is_dir() and any(p.glob("*.py"))}
    for name, module in list(sys.modules.items()):
        top = name.partition(".")[0]
        file = getattr(module, "__file__", None)
        if top not in local or not file:
            continue
        path = Path(file).resolve()
        if not path.is_relative_to(directory) and any(
            path.is_relative_to(other) for other in other_directories
        ):
            del sys.modules[name]


def load_cases(paths: list[str]) -> dict[str, Case]:
    """Import every evaluation file and return the cases they register."""
    clear_cases()
    files = discover_eval_files(paths)
    _loaded_directories.update(f.parent for f in files)
    for file in files:
        _forget_shadowed(file.parent, _loaded_directories)
        # This file's folder is searched first, then the project root.
        for directory in (os.getcwd(), str(file.parent)):
            if directory in sys.path:
                sys.path.remove(directory)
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
