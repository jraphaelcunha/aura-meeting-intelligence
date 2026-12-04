"""Lightweight PII/PHI upload warning scanner and error/log secret sanitizer."""

import re

from app.domain.models import PiiWarning

_PII_PATTERNS: tuple[tuple[str, re.Pattern[str], str], ...] = (
    (
        "email",
        re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
        "Email address pattern(s) detected in transcript.",
    ),
    (
        "phone",
        re.compile(
            r"(?<!\d)(?:\+?\d{1,3}[\s.-]?)?(?:\(\d{2,4}\)|\d{3})[\s.-]?\d{3,4}[\s.-]?\d{4}(?!\d)"
        ),
        "Phone number pattern(s) detected in transcript.",
    ),
    (
        "ssn",
        re.compile(r"\b\d{3}-\d{2}-\d{4}\b"),
        "US Social Security Number pattern(s) detected in transcript.",
    ),
    (
        "mrn",
        re.compile(r"\bMRN[-:#\s]*\d{5,10}\b", re.IGNORECASE),
        "Medical Record Number (MRN) pattern(s) detected in transcript.",
    ),
)

_SECRET_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"AIza[0-9A-Za-z\-_]{20,}"), "[REDACTED_GEMINI_KEY]"),
    (re.compile(r"\bAQ\.[0-9A-Za-z\-_.]{20,}"), "[REDACTED_API_KEY]"),
    (re.compile(r"\bsk-[0-9A-Za-z\-_]{16,}"), "[REDACTED_SECRET_KEY]"),
    (re.compile(r"(?i)\b(Bearer|Token)\s+[0-9A-Za-z\-_.=+/]{8,}"), r"\1 [REDACTED_TOKEN]"),
    (
        re.compile(r"(?i)\b(api[_-]?key|key|token|password|secret)\s*([=:])\s*([^\s,;\"']+)"),
        r"\1\2[REDACTED]",
    ),
)


def scan_pii_warnings(text: str) -> list[PiiWarning]:
    """Scan uploaded transcript text for PII/PHI patterns without echoing matched values."""
    if not text:
        return []

    warnings: list[PiiWarning] = []
    for category, pattern, message in _PII_PATTERNS:
        matches = pattern.findall(text)
        if matches:
            warnings.append(
                PiiWarning(
                    category=category,  # type: ignore[arg-type]
                    count=len(matches),
                    message=message,
                )
            )
    return warnings


def sanitize_error_message(message: str, api_key: str = "") -> str:
    """Mask API keys, auth tokens, and password values from exception or log strings."""
    if not message:
        return ""
    sanitized = message
    cleaned_key = api_key.strip()
    if cleaned_key:
        sanitized = sanitized.replace(cleaned_key, "[REDACTED_API_KEY]")
    for pattern, replacement in _SECRET_PATTERNS:
        sanitized = pattern.sub(replacement, sanitized)
    return sanitized
