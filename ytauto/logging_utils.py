"""Logging helpers: readable stage logs with secret masking.

Every log line passes through :func:`redact` so a leaked API key never reaches
the GitHub Actions log, even if a third-party library echoes it.
"""

from __future__ import annotations

import logging
import os
import re
import sys
import time
from contextlib import contextmanager
from typing import Iterable

_SECRET_ENV_HINTS = (
    "KEY",
    "TOKEN",
    "SECRET",
    "PASSWORD",
    "CREDENTIAL",
)

_known_secrets: set[str] = set()
_PATTERNS = [
    re.compile(r"(key=)[A-Za-z0-9_\-]{8,}"),
    re.compile(r"(Bearer\s+)[A-Za-z0-9_\-\.]{8,}"),
    re.compile(r"(api[_-]?key[\"']?\s*[:=]\s*[\"']?)[A-Za-z0-9_\-]{8,}", re.I),
]


def register_secrets(values: Iterable[str]) -> None:
    for value in values:
        if value and len(value) >= 6:
            _known_secrets.add(value)


def register_env_secrets() -> None:
    """Register the values of secret-looking environment variables."""
    for name, value in os.environ.items():
        if any(hint in name.upper() for hint in _SECRET_ENV_HINTS):
            if value and len(value) >= 6:
                _known_secrets.add(value)


def redact(text: str) -> str:
    for secret in sorted(_known_secrets, key=len, reverse=True):
        if secret in text:
            text = text.replace(secret, "***redacted***")
    for pattern in _PATTERNS:
        text = pattern.sub(lambda m: m.group(1) + "***redacted***", text)
    return text


class _RedactingFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return redact(super().format(record))


def setup_logging(level: str = "INFO") -> None:
    register_env_secrets()
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(
        _RedactingFormatter("%(asctime)s | %(levelname)-7s | %(message)s", "%H:%M:%S")
    )
    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(getattr(logging, level.upper(), logging.INFO))
    # Third-party libraries are noisy during long renders.
    for noisy in ("urllib3", "PIL", "onnxruntime", "phonemizer"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)


@contextmanager
def stage(name: str, logger: logging.Logger | None = None):
    """Time a pipeline stage and log its duration."""
    log = logger or logging.getLogger("ytauto")
    started = time.time()
    log.info("▶ %s", name)
    try:
        yield
    finally:
        log.info("✓ %s (%.1fs)", name, time.time() - started)


def set_logging(level: str = "INFO") -> None:
    """Alias kept for the CLI entry point."""
    setup_logging(level)
