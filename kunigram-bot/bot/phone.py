"""Helpers for KuniGram virtual phone numbers (+69 XXXXX)."""

from __future__ import annotations

import re
import secrets
from typing import Optional

COUNTRY_CODE = "69"
SUBSCRIBER_DIGITS = 5
FULL_LENGTH = len(COUNTRY_CODE) + SUBSCRIBER_DIGITS  # 7 digits: 69XXXXX
MAX_NUMBER_VALUE = 10**SUBSCRIBER_DIGITS  # 100_000 unique numbers (00000..99999)

_DIGITS_RE = re.compile(r"\D+")
_VALID_FULL_RE = re.compile(rf"^{COUNTRY_CODE}\d{{{SUBSCRIBER_DIGITS}}}$")


def normalize_phone(raw: Optional[str]) -> Optional[str]:
    """Normalize a +69 XXXXX phone string to '69XXXXX', or None if invalid."""
    if not raw:
        return None
    digits = _DIGITS_RE.sub("", raw)
    if _VALID_FULL_RE.match(digits):
        return digits
    return None


def is_kunigram_phone(raw: Optional[str]) -> bool:
    """Return True if raw represents a valid KuniGram +69 XXXXX number."""
    return normalize_phone(raw) is not None


def format_phone(raw: str) -> str:
    """Format '6912345' (or '+69 12345') as '+69 12345'."""
    normalized = normalize_phone(raw)
    if normalized is None:
        raise ValueError(f"Invalid KuniGram phone number: {raw!r}")
    return f"+{COUNTRY_CODE} {normalized[len(COUNTRY_CODE):]}"


def generate_candidate_phone() -> str:
    """Generate a random normalized +69 XXXXX number (e.g. '6904219')."""
    suffix = secrets.randbelow(MAX_NUMBER_VALUE)
    return f"{COUNTRY_CODE}{suffix:0{SUBSCRIBER_DIGITS}d}"
