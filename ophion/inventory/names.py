"""Canonical Store names shared by persistence and display validation."""
import unicodedata
from typing import Optional

MAX_NAME = 128
_BIDI_OVERRIDES = {"‪", "‫", "‬", "‭", "‮", "⁦", "⁧", "⁨", "⁩"}


def clean_name(text: str) -> str:
    return unicodedata.normalize("NFC", str(text or "")).strip()


def validate_name(name: str, what: str = "Name") -> Optional[str]:
    """Problem with a group name / host alias, or ``None`` when it is fine."""

    text = clean_name(name)
    if not text:
        return f"{what} cannot be empty."
    if len(text) > MAX_NAME:
        return f"{what} is longer than {MAX_NAME} characters."
    if "/" in text:
        return f"{what} must not contain '/'."
    for ch in text:
        category = unicodedata.category(ch)
        if category in ("Cc", "Zl", "Zp") or ch in _BIDI_OVERRIDES:
            return f"{what} must not contain control characters or line breaks."
    return None
