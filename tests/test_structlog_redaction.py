"""Unit tests for MATRIX_LLM_API_KEY redaction in structlog (P22)."""

import os


def _run_redact(event_dict: dict, api_key: str) -> dict:
    """Call _redact_secrets with a patched env var."""
    from matrix_core import _redact_secrets

    original = os.environ.get("MATRIX_LLM_API_KEY")
    try:
        if api_key:
            os.environ["MATRIX_LLM_API_KEY"] = api_key
        elif "MATRIX_LLM_API_KEY" in os.environ:
            del os.environ["MATRIX_LLM_API_KEY"]
        return _redact_secrets(None, "info", event_dict)
    finally:
        if original is None:
            os.environ.pop("MATRIX_LLM_API_KEY", None)
        else:
            os.environ["MATRIX_LLM_API_KEY"] = original


def test_api_key_in_event_is_redacted():
    key = "sk-test-secret-key"
    result = _run_redact({"event": f"calling LLM with key={key}"}, key)
    assert key not in result["event"]
    assert "[REDACTED]" in result["event"]


def test_api_key_in_arbitrary_field_is_redacted():
    key = "sk-test-secret-key"
    result = _run_redact({"url": f"https://api.example.com?key={key}"}, key)
    assert key not in result["url"]
    assert "[REDACTED]" in result["url"]


def test_no_key_set_leaves_event_unchanged():
    result = _run_redact({"event": "normal log message"}, api_key="")
    assert result["event"] == "normal log message"


def test_non_string_fields_are_not_touched():
    key = "sk-test-secret"
    result = _run_redact({"event": "ok", "count": 42, "data": [1, 2, 3]}, key)
    assert result["count"] == 42
    assert result["data"] == [1, 2, 3]


def test_returns_mutated_event_dict():
    key = "sk-test-secret"
    d = {"event": f"token={key}"}
    result = _run_redact(d, key)
    assert result is d


def test_api_key_in_nested_dict_is_redacted():
    key = "sk-nested-secret"
    result = _run_redact({"error": {"message": f"auth failed: {key}"}}, key)
    assert key not in result["error"]["message"]
    assert "[REDACTED]" in result["error"]["message"]


def test_api_key_in_list_field_is_redacted():
    key = "sk-list-secret"
    result = _run_redact({"tags": [f"key={key}", "other"]}, key)
    assert key not in result["tags"][0]
    assert "[REDACTED]" in result["tags"][0]
    assert result["tags"][1] == "other"
