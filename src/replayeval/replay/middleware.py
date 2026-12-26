"""ASGI middleware that records requests and responses, masked, for replay."""

from __future__ import annotations

import json
import logging
import random
import threading
import uuid
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs

from replayeval.replay.masking import mask_data, mask_text
from replayeval.storage.local import ensure_storage

logger = logging.getLogger(__name__)


class ReplayMiddleware:
    """app.add_middleware(ReplayMiddleware, paths=["/chat"])

    Records JSON, form and text bodies. Headers are never recorded. A body larger
    than max_body bytes, or of another content type, is left out. sample_rate is the
    share of requests recorded. The file is rotated at max_file_bytes, keeping
    max_files files. Requests that make the application raise are recorded as 500.
    """

    def __init__(
        self,
        app: Any,
        storage_path: str = ".replayeval/recordings",
        paths: Iterable[str] | None = None,
        mask: Callable[[Any], Any] = mask_data,
        max_body: int = 100_000,
        sample_rate: float = 1.0,
        max_file_bytes: int = 10_000_000,
        max_files: int = 5,
    ) -> None:
        if not 0 <= sample_rate <= 1 or max_files < 1:
            raise ValueError("sample_rate must be from 0 to 1 and max_files at least 1")
        self.sample_rate = sample_rate
        self.max_file_bytes = max_file_bytes
        self.max_files = max_files
        self.app = app
        self.storage_path = Path(storage_path)
        self.paths = set(paths) if paths is not None else None
        self.mask = mask
        self.max_body = max_body
        self._lock = threading.Lock()

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        if (
            scope["type"] != "http"
            or (self.paths is not None and scope["path"] not in self.paths)
            or random.random() >= self.sample_rate
        ):
            await self.app(scope, receive, send)
            return

        request, response = bytearray(), bytearray()
        status = 500
        content_types = {"request": _content_type(scope.get("headers", [])), "response": ""}

        async def receive_and_copy() -> Any:
            message = await receive()
            if message["type"] == "http.request" and len(request) <= self.max_body:
                request.extend(message.get("body", b""))
            return message

        async def send_and_copy(message: Any) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                content_types["response"] = _content_type(message.get("headers", []))
            elif message["type"] == "http.response.body" and len(response) <= self.max_body:
                response.extend(message.get("body", b""))
            await send(message)

        try:
            await self.app(scope, receive_and_copy, send_and_copy)
        finally:  # failed requests are the ones most worth replaying
            try:
                self._write(scope, status, bytes(request), bytes(response), content_types)
            except Exception:  # recording must never break the application
                logger.exception("replayeval could not record a request")

    def _write(
        self,
        scope: Any,
        status: int,
        request: bytes,
        response: bytes,
        content_types: dict[str, str],
    ) -> None:
        record = {
            "id": uuid.uuid4().hex,
            "method": scope["method"],
            "path": mask_text(scope["path"]),
            "query": self.mask(_flatten(scope.get("query_string", b"").decode("latin-1"))),
            "body": self._body(request, content_types["request"]),
            "status": status,
            "response": self._body(response, content_types["response"]),
        }
        if self.storage_path.name == "recordings":
            ensure_storage(str(self.storage_path.parent))
        self.storage_path.mkdir(parents=True, exist_ok=True)
        line = json.dumps(record, ensure_ascii=False) + "\n"
        with self._lock:
            self._rotate(len(line.encode()))
            with (self.storage_path / "requests.jsonl").open("a", encoding="utf-8") as f:
                f.write(line)

    def _rotate(self, incoming: int) -> None:
        current = self.storage_path / "requests.jsonl"
        if not current.exists() or current.stat().st_size + incoming <= self.max_file_bytes:
            return
        numbered = [self.storage_path / f"requests.{i}.jsonl" for i in range(1, self.max_files)]
        if not numbered:
            current.unlink()
            return
        numbered[-1].unlink(missing_ok=True)
        for newer, older in zip(reversed(numbered[:-1]), reversed(numbered[1:]), strict=True):
            if newer.exists():
                newer.replace(older)
        current.replace(numbered[0])

    def _body(self, raw: bytes, content_type: str) -> Any:
        if not raw or len(raw) > self.max_body:
            return None
        text = raw.decode("utf-8", errors="replace")
        if "json" in content_type:
            try:
                return self.mask(json.loads(text))
            except ValueError:
                return None  # cannot mask by key, so do not keep it
        if content_type == "application/x-www-form-urlencoded":
            return self.mask(_flatten(text))
        if content_type.startswith("text/"):
            return self.mask(text)
        return None


def _content_type(headers: Iterable[tuple[bytes, bytes]]) -> str:
    for key, value in headers:
        if key.lower() == b"content-type":
            return value.decode("latin-1").split(";")[0].strip().lower()
    return ""


def _flatten(query: str) -> dict[str, Any]:
    parsed = parse_qs(query, keep_blank_values=True)
    return {k: v[0] if len(v) == 1 else v for k, v in parsed.items()}
