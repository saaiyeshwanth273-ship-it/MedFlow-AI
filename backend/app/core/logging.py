"""Structured JSON logging with request correlation IDs and sensitive-key redaction."""

from __future__ import annotations

import json
import logging
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Any

correlation_id_ctx: ContextVar[str] = ContextVar("correlation_id", default="-")

_REDACTED_KEYS = frozenset(
    {"password", "password_hash", "token", "access_token", "csrf_token", "secret", "authorization"}
)


def sanitize_log_payload(data: dict[str, Any]) -> dict[str, Any]:
    """Strip or mask any sensitive field names before emitting structured logs."""
    cleaned: dict[str, Any] = {}
    for key, val in data.items():
        if key.lower() in _REDACTED_KEYS:
            cleaned[key] = "[REDACTED]"
        elif isinstance(val, dict):
            cleaned[key] = sanitize_log_payload(val)
        else:
            cleaned[key] = val
    return cleaned


class JsonFormatter(logging.Formatter):
    """Format log records as single-line JSON without sensitive values."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "correlation_id": correlation_id_ctx.get(),
            "message": record.getMessage(),
        }
        extra_fields = getattr(record, "extra_fields", None)
        if isinstance(extra_fields, dict):
            payload["fields"] = sanitize_log_payload(extra_fields)
        return json.dumps(payload, default=str)


def configure_logging() -> logging.Logger:
    """Configure the root medflow structured JSON logger once."""
    logger = logging.getLogger("medflow")
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(JsonFormatter())
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False
    return logger
