"""Record FastAPI requests for replay."""

from __future__ import annotations


class ReplayMiddleware:
    """Middleware to record FastAPI requests/responses."""

    def __init__(self, app, storage_path: str = ".replayeval/recordings"):
        self.app = app
        self.storage_path = storage_path