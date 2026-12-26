"""Tests for masking, recording and replay."""

import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from replayeval.case import list_cases
from replayeval.replay.loader import cases_from_recordings, load_recordings
from replayeval.replay.masking import mask_data, mask_text
from replayeval.replay.middleware import ReplayMiddleware


@pytest.mark.parametrize(
    "secret",
    [
        "alice@example.com",
        "555-123-4567",
        "(555) 123-4567",
        "+1 (555) 123-4567",
        "+44 20 7946 0958",
        "+34 612 34 56 78",
        "5551234567",
        "4111 1111 1111 1111",
        "DE89 3704 0044 0532 0130 00",
        "123-45-6789",
        "192.168.10.24",
        "sk-ant-api03-abcdefghijklmnop",
    ],
)
def test_masked(secret):
    masked = mask_text(f"value: {secret}.")
    assert secret not in masked and "[REDACTED" in masked


@pytest.mark.parametrize(
    "text", ["within 14 days", "on 2026-12-26 at 10:30", "version 3.12.9", "$1,299.00"]
)
def test_not_masked(text):
    assert mask_text(text) == text


def test_mask_data_by_key():
    data = {"fullName": "Alice Smith", "max_tokens": 100, "items": [{"password": "x"}]}
    assert mask_data(data) == {
        "fullName": "[REDACTED]",
        "max_tokens": 100,
        "items": [{"password": "[REDACTED]"}],
    }


def test_record_and_replay():
    app = FastAPI()
    app.add_middleware(ReplayMiddleware, paths=["/chat"])

    @app.post("/chat")
    def chat(body: dict):
        return {"reply": "mail bob@example.com"}

    client = TestClient(app)
    response = client.post(
        "/chat?phone=5551234567",
        json={"message": "I am alice@example.com"},
        headers={"Authorization": "Bearer abcdefgh12345"},
    )
    assert response.json() == {"reply": "mail bob@example.com"}  # the app is unaffected

    (recording,) = load_recordings(".replayeval/recordings")
    stored = json.dumps(recording.__dict__)
    for secret in ("alice@", "bob@", "5551234567", "abcdefgh12345"):
        assert secret not in stored
    assert recording.input == {"message": "I am [REDACTED_EMAIL]"}
    assert cases_from_recordings(".replayeval/recordings", lambda body: None) == 1
    assert len(list_cases()) == 1
