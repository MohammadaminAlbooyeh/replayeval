"""Test decorator and registry for replayeval."""

from __future__ import annotations

from typing import Callable, Dict, Optional

from replayeval.models import Case


# Global registry of registered test cases
_REGISTRY: Dict[str, Case] = {}


def case(name: Optional[str] = None) -> Callable:
    """Decorator to register a function as a test case.

    Usage:
        @case("my_case")
        def my_case():
            return {...}
    """

    def decorator(func: Callable) -> Callable:
        key = name or func.__name__
        _REGISTRY[key] = Case(name=key, func=func)
        return func

    return decorator


def get_case(name: str) -> Optional[Case]:
    """Retrieve a registered case by name."""
    return _REGISTRY.get(name)


def list_cases() -> Dict[str, Case]:
    """Return all registered test cases."""
    return dict(_REGISTRY)