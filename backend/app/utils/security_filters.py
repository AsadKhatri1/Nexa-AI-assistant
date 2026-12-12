from __future__ import annotations

import re
from typing import Optional

_SECRET_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("OpenAI / OpenRouter API key", re.compile(r"\bsk-(?:or-v1-|proj-)?[A-Za-z0-9_-]{16,}\b")),
    ("AWS Access Key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("GitHub Token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b")),
    ("Private Key Block", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
    (
        "Explicit Password/Secret Assignment",
        re.compile(
            r"(?i)\b(?:my\s+)?(?:password|passcode|api[\s_-]?key|secret[\s_-]?key|access[\s_-]?token|pin\s*code)\s*(?:is|=|:)\s*\S{4,}"
        ),
    ),
]


def detect_sensitive_credentials(text: str) -> Optional[str]:
    """Return a human-readable warning reason if sensitive credentials are detected."""
    if not text:
        return None
    for label, pattern in _SECRET_PATTERNS:
        if pattern.search(text):
            return (
                f"Potential sensitive credential detected ({label}). "
                "For your security, Nexa does not store passwords, API keys, or secrets in ordinary notes. "
                "Please use a dedicated password manager or secrets vault instead."
            )
    return None
