"""Structured JSON logging with structlog and automatic token redaction."""

import logging
import re
import sys
from typing import Any

import structlog
from app.core.config import get_settings

SENSITIVE_KEY_NAMES = frozenset({
    "access_token",
    "refresh_token",
    "page_access_token",
    "user_token",
    "token",
    "secret",
    "app_secret",
    "password",
    "password_hash",
    "authorization",
    "cookie",
    "access_token_encrypted",
    "refresh_token_encrypted",
    "x_hub_signature_256",
})

# Patterns for Bearer JWTs, Meta EAA.../IGQ... tokens, Fernet gAAAAA... ciphertexts
TOKEN_PATTERNS = [
    re.compile(r"(Bearer\s+)[A-Za-z0-9\-_]+\.[A-Za-z0-9\-_]+\.[A-Za-z0-9\-_]+", re.IGNORECASE),
    re.compile(r"\b(?:EAA[A-Za-z0-9_-]{10,})\b"),
    re.compile(r"\b(?:IGQ[A-Za-z0-9_-]{10,})\b"),
    re.compile(r"\b(?:IGAA[A-Za-z0-9_-]{10,})\b"),
    re.compile(r"(access_token=)[^&\s]+", re.IGNORECASE),
    re.compile(r"(client_secret=)[^&\s]+", re.IGNORECASE),
]

REDACTED = "[REDACTED]"


def redact_string(value: str) -> str:
    """Redact token-like substrings from a string."""
    result = value
    for pattern in TOKEN_PATTERNS:
        if pattern.groups:
            result = pattern.sub(rf"\1{REDACTED}", result)
        else:
            result = pattern.sub(REDACTED, result)
    return result


def redact_value(key: str | None, value: Any) -> Any:
    """Recursively redact sensitive keys and token patterns from log structures."""
    if key and key.lower().strip() in SENSITIVE_KEY_NAMES:
        return REDACTED
    if isinstance(value, dict):
        return {k: redact_value(str(k), v) for k, v in value.items()}
    if isinstance(value, list):
        return [redact_value(None, item) for item in value]
    if isinstance(value, tuple):
        return tuple(redact_value(None, item) for item in value)
    if isinstance(value, str):
        return redact_string(value)
    return value


def redact_sensitive_processor(
    _logger: Any, _method_name: str, event_dict: dict[str, Any]
) -> dict[str, Any]:
    """Structlog processor that redacts tokens and secrets before emission."""
    return {k: redact_value(str(k), v) for k, v in event_dict.items()}


def setup_logging() -> None:
    """Configure structured logging for the application."""
    settings = get_settings()

    if settings.log_format == "json":
        renderer = structlog.processors.JSONRenderer()
    else:
        renderer = structlog.dev.ConsoleRenderer()

    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.stdlib.filter_by_level,
            structlog.stdlib.add_logger_name,
            structlog.stdlib.add_log_level,
            structlog.stdlib.PositionalArgumentsFormatter(),
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            structlog.processors.UnicodeDecoder(),
            redact_sensitive_processor,
            renderer,
        ],
        context_class=dict,
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )

    logging.basicConfig(
        format="%(message)s",
        stream=sys.stdout,
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
    )

    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
    logging.getLogger("sqlalchemy.engine").setLevel(
        logging.INFO if settings.debug else logging.WARNING
    )


def get_logger(name: str | None = None) -> structlog.stdlib.BoundLogger:
    """Return a bound structlog logger."""
    return structlog.get_logger(name)
