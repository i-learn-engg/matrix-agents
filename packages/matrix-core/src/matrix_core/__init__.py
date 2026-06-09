"""matrix-core: Pipeline service for Matrix Agents."""

import os
from collections.abc import MutableMapping
from typing import Any

import structlog
from dotenv import load_dotenv

load_dotenv()


def _redact_value(value: Any, key: str) -> Any:
    """Recursively replace key in strings within dicts, lists, and plain strings."""
    if isinstance(value, str):
        return value.replace(key, "[REDACTED]") if key in value else value
    if isinstance(value, dict):
        return {k: _redact_value(v, key) for k, v in value.items()}
    if isinstance(value, list):
        return [_redact_value(item, key) for item in value]
    return value


def _redact_secrets(
    logger: Any, method: str, event_dict: MutableMapping[str, Any]
) -> MutableMapping[str, Any]:
    """Redact MATRIX_LLM_API_KEY from all log output (P22).

    Runs before any renderer so the key never reaches stdout/stderr.
    Re-reads the key at call time so tests can patch os.environ.
    Traverses nested dicts and lists so secrets in structured fields are caught.
    """
    key = os.getenv("MATRIX_LLM_API_KEY", "")
    if key:
        for field in list(event_dict):
            event_dict[field] = _redact_value(event_dict[field], key)
    return event_dict


structlog.configure(
    processors=[
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        structlog.processors.StackInfoRenderer(),
        _redact_secrets,
        structlog.dev.ConsoleRenderer()
        if os.getenv("MATRIX_LOG_LEVEL", "INFO") == "DEBUG"
        else structlog.processors.JSONRenderer(),
    ],
    wrapper_class=structlog.make_filtering_bound_logger(
        getattr(__import__("logging"), os.getenv("MATRIX_LOG_LEVEL", "INFO"))
    ),
    context_class=dict,
    logger_factory=structlog.PrintLoggerFactory(),
)
