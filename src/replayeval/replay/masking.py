"""Redact personal data and secrets.

Pattern-based, so it cannot find names or addresses written in free text. It errs
towards masking: any 9 to 15 digit number is treated as a possible phone number.
"""

from __future__ import annotations

import re
from typing import Any

_EMAIL = re.compile(r"[\w.%+-]+@[\w-]+(?:\.[\w-]+)+")
_SECRET = re.compile(
    r"\b(?:sk|pk|rk)-[A-Za-z0-9_-]{16,}"
    r"|\bAKIA[0-9A-Z]{16}\b"
    r"|\bgh[pousr]_[A-Za-z0-9]{20,}"
    r"|\beyJ[\w-]+\.[\w-]+\.[\w-]+"
    r"|(?<=Bearer )[\w.~+/=-]{8,}"
)
_IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){2,7}(?: ?[A-Z0-9]{1,3})?\b")
_CARD = re.compile(r"(?<![\w.])\d(?:[ -]?\d){12,18}(?![\w.])")
_SSN = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
_IPV4 = re.compile(r"\b(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)\b")
_PHONE = re.compile(r"(?<![\w.])(?:\+\s?)?(?:\(\d{1,4}\)[\s.-]?)?\d(?:[\s.()-]{0,2}\d){6,14}(?!\w)")
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")

_SENSITIVE_KEYS = {
    "password", "passwd", "secret", "token", "access_token", "refresh_token", "api_key",
    "apikey", "authorization", "cookie", "ssn", "email", "phone", "phone_number", "name",
    "first_name", "last_name", "full_name", "address", "date_of_birth", "dob", "iban",
    "card_number", "credit_card",
}  # fmt: skip


def mask_emails(text: str) -> str:
    return _EMAIL.sub("[REDACTED_EMAIL]", text)


def _phone(match: re.Match[str]) -> str:
    value = match.group()
    digits = sum(c.isdigit() for c in value)
    if _DATE.match(value) or not (9 <= digits <= 15 or (value.startswith("+") and digits >= 7)):
        return value
    return "[REDACTED_PHONE]"


def mask_phones(text: str) -> str:
    return _PHONE.sub(_phone, text)


def _card(match: re.Match[str]) -> str:
    digits = [int(c) for c in match.group() if c.isdigit()][::-1]
    total = sum(d if i % 2 == 0 else sum(divmod(d * 2, 10)) for i, d in enumerate(digits))
    return "[REDACTED_CARD]" if total % 10 == 0 else match.group()


def mask_text(text: str) -> str:
    text = _SECRET.sub("[REDACTED_SECRET]", text)
    text = mask_emails(text)
    text = _IBAN.sub("[REDACTED_IBAN]", text)
    text = _CARD.sub(_card, text)
    text = _SSN.sub("[REDACTED_SSN]", text)
    text = _IPV4.sub("[REDACTED_IP]", text)
    return mask_phones(text)


def _is_sensitive(key: str) -> bool:
    snake = re.sub(r"(?<=[a-z])(?=[A-Z])", "_", key).lower().replace("-", "_")
    return snake in _SENSITIVE_KEYS


def mask_data(value: Any) -> Any:
    """Mask a JSON-like structure: by key name, then by pattern in every string."""
    if isinstance(value, dict):
        return {
            mask_text(str(k)): "[REDACTED]" if _is_sensitive(str(k)) and v else mask_data(v)
            for k, v in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [mask_data(v) for v in value]
    if isinstance(value, str):
        return mask_text(value)
    if isinstance(value, int) and not isinstance(value, bool) and abs(value) >= 10**8:
        return "[REDACTED_NUMBER]"
    return value
