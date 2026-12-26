"""Automatic token tracking for the Anthropic and OpenAI Python SDKs.

While a run is active the SDK resource methods are wrapped. A response without
usage (for example a raw or OpenAI streaming response) makes the case's cost
unknown instead of too low.
"""

from __future__ import annotations

import functools
import importlib
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any

from replayeval.context import get_context, price, record_tracked
from replayeval.tracking.tokens import Usage

# The OpenAI stream() helpers call create(), so create covers them.
_METHODS = [
    ("anthropic.resources.messages", ("Messages", "AsyncMessages"), ("create", "parse")),
    ("anthropic.resources.beta.messages", ("Messages", "AsyncMessages"), ("create", "parse")),
    (
        "openai.resources.chat.completions",
        ("Completions", "AsyncCompletions"),
        ("create", "parse"),
    ),
    ("openai.resources.responses", ("Responses", "AsyncResponses"), ("create", "parse")),
]
_STREAM_MANAGERS = [
    ("MessageStreamManager", "__exit__"),
    ("BetaMessageStreamManager", "__exit__"),
    ("AsyncMessageStreamManager", "__aexit__"),
    ("BetaAsyncMessageStreamManager", "__aexit__"),
]

# Set inside a tracked call (parse may call create) and around judge calls.
_SKIP: ContextVar[bool] = ContextVar("replayeval_skip_tracking", default=False)
_LOCK = threading.Lock()
_originals: list[tuple[type, str, Any]] = []
_users = 0


@contextmanager
def suppressed() -> Iterator[None]:
    token = _SKIP.set(True)
    try:
        yield
    finally:
        _SKIP.reset(token)


def read_usage(response: Any, requested: str) -> Usage | None:
    usage = getattr(response, "usage", None)
    if usage is None:
        return None
    first = getattr(usage, "input_tokens", None)
    if first is None:
        first = getattr(usage, "prompt_tokens", None)
    output = getattr(usage, "output_tokens", None)
    if output is None:
        output = getattr(usage, "completion_tokens", None)
    if not isinstance(first, int) or not isinstance(output, int):
        return None
    # Anthropic reports cached tokens separately. Writes cost 1.25x, reads at most 0.1x.
    written = getattr(usage, "cache_creation_input_tokens", None) or 0
    read = getattr(usage, "cache_read_input_tokens", None) or 0
    context = get_context()
    prices = context.config.prices if context else {}
    served = getattr(response, "model", None) or requested
    billed = round(first + 1.25 * written + 0.1 * read)
    cost = price(served, billed, output, prices)
    if cost is None:
        cost = price(requested, billed, output, prices)
    return Usage(served, first + written + read, output, cost, auto=True)


def _wrap(original: Callable[..., Any], is_async: bool) -> Callable[..., Any]:
    def note(response: Any, kwargs: dict[str, Any]) -> None:
        model = str(kwargs.get("model", ""))
        record_tracked(read_usage(response, model), model)

    if is_async:

        @functools.wraps(original)
        async def async_wrapper(*args: Any, **kwargs: Any) -> Any:
            if _SKIP.get():
                return await original(*args, **kwargs)
            with suppressed():
                response = await original(*args, **kwargs)
            note(response, kwargs)
            return response

        return async_wrapper

    @functools.wraps(original)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        if _SKIP.get():
            return original(*args, **kwargs)
        with suppressed():
            response = original(*args, **kwargs)
        note(response, kwargs)
        return response

    return wrapper


def _note_stream(manager: Any) -> None:
    """Read the usage of an Anthropic messages.stream() when its block ends."""
    if _SKIP.get():
        return
    stream = next((v for k, v in vars(manager).items() if k.endswith("__stream")), None)
    if stream is None:
        return
    try:
        message = stream.current_message_snapshot
    except Exception:  # closed before the first event
        message = None
    model = getattr(message, "model", "")
    record_tracked(read_usage(message, model), model)


def _wrap_exit(original: Callable[..., Any], is_async: bool) -> Callable[..., Any]:
    if is_async:

        @functools.wraps(original)
        async def async_exit(self: Any, *args: Any) -> Any:
            _note_stream(self)
            return await original(self, *args)

        return async_exit

    @functools.wraps(original)
    def exit_(self: Any, *args: Any) -> Any:
        _note_stream(self)
        return original(self, *args)

    return exit_


def _patch(owner: type, name: str, replacement: Any) -> None:
    _originals.append((owner, name, owner.__dict__[name]))
    setattr(owner, name, replacement)


def _install() -> None:
    for module_name, classes, methods in _METHODS:
        try:
            module = importlib.import_module(module_name)
        except ImportError:
            continue
        for class_name in classes:
            owner = getattr(module, class_name, None)
            for method in methods:
                if owner is not None and method in owner.__dict__:
                    wrapped = _wrap(owner.__dict__[method], class_name.startswith("Async"))
                    _patch(owner, method, wrapped)
    try:
        streaming = importlib.import_module("anthropic.lib.streaming")
    except ImportError:
        return
    for class_name, method in _STREAM_MANAGERS:
        owner = getattr(streaming, class_name, None)
        if owner is not None and method in owner.__dict__:
            _patch(owner, method, _wrap_exit(owner.__dict__[method], method == "__aexit__"))


@contextmanager
def tracking(enabled: bool = True) -> Iterator[None]:
    global _users
    if not enabled:
        yield
        return
    with _LOCK:
        if _users == 0:
            _install()
        _users += 1
    try:
        yield
    finally:
        with _LOCK:
            _users -= 1
            if _users == 0:
                while _originals:
                    owner, name, original = _originals.pop()
                    setattr(owner, name, original)
