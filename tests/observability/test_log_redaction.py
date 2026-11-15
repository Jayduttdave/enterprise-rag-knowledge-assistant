"""Tests for security-first log and telemetry redaction."""

import pytest
from app.observability.redaction import (
    is_sensitive_key,
    is_vector_list,
    redact_headers,
    redact_sensitive_data,
    redact_string,
)


def test_is_sensitive_key():
    """Verify that common sensitive key variants are flagged for redaction."""
    assert is_sensitive_key("password") is True
    assert is_sensitive_key("Password") is True
    assert is_sensitive_key("api_key") is True
    assert is_sensitive_key("x-api-key") is True
    assert is_sensitive_key("authorization") is True
    assert is_sensitive_key("auth_token") is True
    assert is_sensitive_key("client_secret") is True
    assert is_sensitive_key("database_url") is True
    assert is_sensitive_key("openai_api_key") is True
    assert is_sensitive_key("cookie") is True

    # Non-sensitive keys
    assert is_sensitive_key("request_id") is False
    assert is_sensitive_key("route") is False
    assert is_sensitive_key("status_code") is False
    assert is_sensitive_key("duration_ms") is False
    assert is_sensitive_key("total_results") is False


def test_redact_string_patterns():
    """Verify regex patterns for bearer tokens, OpenAI keys, JWTs, and db URLs."""
    # Bearer token
    s1 = "Request header Authorization: Bearer secret_access_token_12345"
    redacted1 = redact_string(s1)
    assert "secret_access_token_12345" not in redacted1
    assert "Bearer [REDACTED]" in redacted1

    # OpenAI style key
    s2 = "Connecting with key sk-1234567890abcdef1234567890"
    redacted2 = redact_string(s2)
    assert "sk-1234567890abcdef1234567890" not in redacted2
    assert "[REDACTED_API_KEY]" in redacted2

    # Database URL with password
    s3 = "Database connection postgresql+asyncpg://admin:super_secret_password_99@db.prod.internal:5432/rag_db"
    redacted3 = redact_string(s3)
    assert "super_secret_password_99" not in redacted3
    assert "admin:***@" in redacted3

    # Safe text remains unchanged
    safe_text = "Vector search executed for query 'data retention' in 18.2ms"
    assert redact_string(safe_text) == safe_text


def test_is_vector_list_detection():
    """Verify detection of raw numerical vector lists to prevent vector leakage."""
    vector_384 = [0.0123] * 384
    assert is_vector_list(vector_384) is True

    vector_16 = [0.5] * 16
    assert is_vector_list(vector_16) is True

    # Small list or non-numerical list
    assert is_vector_list([1, 2, 3]) is False
    assert is_vector_list(["a", "b", "c", "d"] * 5) is False
    assert is_vector_list("not a list") is False


def test_redact_sensitive_data_nested_dict():
    """Verify recursive redaction across nested dictionaries and lists."""
    payload = {
        "request_id": "req-12345",
        "route": "/api/v1/ask",
        "user_credentials": {
            "password": "ClearTextPassword123",
            "api_key": "sk-secret9988776655443322",
        },
        "query": "What is the policy for data retention?",
        "connection": "postgresql://postgres:secret_pass@localhost:5432/rag_db",
        "query_embedding": [0.05] * 384,
        "results": [
            {
                "chunk_id": "c-1",
                "content": "Policy text content here",
                "raw_vector": [0.12] * 384,
            }
        ],
    }

    sanitized = redact_sensitive_data(payload)

    # Sensitive values must be redacted
    assert sanitized["user_credentials"]["password"] == "[REDACTED]"
    assert sanitized["user_credentials"]["api_key"] == "[REDACTED]"
    assert "secret_pass" not in sanitized["connection"]
    assert "postgres:***@" in sanitized["connection"]

    # Raw vectors must be replaced with summary
    assert sanitized["query_embedding"] == "<redacted_vector: 384 dimensions>"
    assert sanitized["results"][0]["raw_vector"] == "<redacted_vector: 384 dimensions>"

    # Safe fields must be preserved
    assert sanitized["request_id"] == "req-12345"
    assert sanitized["route"] == "/api/v1/ask"
    assert sanitized["query"] == "What is the policy for data retention?"
    assert sanitized["results"][0]["content"] == "Policy text content here"


def test_redact_headers():
    """Verify redaction of HTTP request and response headers."""
    headers = {
        "Host": "api.enterprise.internal",
        "Content-Type": "application/json",
        "Authorization": "Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.do_not_leak",
        "X-API-Key": "sk-production-secret-key-123",
        "Cookie": "session_id=abcdef123456; secure=true",
        "X-Request-ID": "corr-id-8899",
    }

    sanitized = redact_headers(headers)
    assert sanitized["Host"] == "api.enterprise.internal"
    assert sanitized["Content-Type"] == "application/json"
    assert sanitized["X-Request-ID"] == "corr-id-8899"

    assert sanitized["Authorization"] == "[REDACTED]"
    assert sanitized["X-API-Key"] == "[REDACTED]"
    assert sanitized["Cookie"] == "[REDACTED]"
    assert "do_not_leak" not in str(sanitized)
    assert "sk-production" not in str(sanitized)

