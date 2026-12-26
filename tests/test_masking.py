"""Tests for the masking module."""

from replayeval.replay.masking import mask_emails, mask_phones


def test_mask_emails():
    assert mask_emails("contact me at alice@example.com") == "contact me at [REDACTED_EMAIL]"


def test_mask_phones():
    assert mask_phones("call 555-123-4567") == "call [REDACTED_PHONE]"