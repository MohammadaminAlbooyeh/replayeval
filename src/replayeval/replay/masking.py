"""Redact personal data from recordings."""

from __future__ import annotations

import re


def mask_emails(text: str) -> str:
    """Replace email addresses with [REDACTED_EMAIL]."""
    return re.sub(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", "[REDACTED_EMAIL]", text)


def mask_phones(text: str) -> str:
    """Replace phone numbers with [REDACTED_PHONE]."""
    return re.sub(r"\b\d{3}[-.\s]?\d{3}[-.\s]?\d{4}\b", "[REDACTED_PHONE]", text)