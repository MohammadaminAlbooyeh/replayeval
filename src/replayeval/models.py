"""Case and Result data models."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Optional


@dataclass
class Case:
    name: str
    func: Callable[..., Any]
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class Result:
    case_name: str
    output: Any
    cost: Optional[float] = None
    tokens: Optional[int] = None
    passed: Optional[bool] = None
    error: Optional[str] = None