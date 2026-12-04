"""Deterministic PII masking before sending text to external AI/LLM endpoints (SEC 03)."""
import re


_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PHONE_RE = re.compile(r"(?<!\d)(?:\+84|0)(?:[\s.\-]?\d){8,10}(?!\d)")
_ID_NUMBER_RE = re.compile(r"\b\d{9,12}\b")


def mask_pii(text):
    """Replace emails, phone numbers, and 9-12 digit IDs with placeholders."""
    if not text:
        return ""
    masked = _EMAIL_RE.sub("[EMAIL]", text)
    masked = _PHONE_RE.sub("[PHONE]", masked)
    masked = _ID_NUMBER_RE.sub("[ID_NUM]", masked)
    return masked
