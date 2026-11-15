"""Security tests verifying telemetry, log, and error secret redaction mechanisms."""

import pytest

from app.observability.redaction import (
    is_sensitive_key,
    is_vector_list,
    redact_sensitive_data,
    redact_string,
)


class TestSecretRedactionSecurity:
    """Rigorous verification that credentials, tokens, and private vectors are never exposed in logs."""

    def test_bearer_token_redaction(self):
        """Verify Bearer token patterns are redacted in strings."""
        raw_header = "Authorization: Bearer secret_bearer_token_abc123456789"
        redacted = redact_string(raw_header)
        assert "secret_bearer_token" not in redacted
        assert "Bearer [REDACTED]" in redacted

    def test_openai_api_key_redaction(self):
        """Verify sk- API key patterns are redacted."""
        raw_msg = "Failed upstream request with key sk-abcdef1234567890xyzABCD to provider"
        redacted = redact_string(raw_msg)
        assert "sk-abcdef1234567890xyzABCD" not in redacted
        assert "[REDACTED_API_KEY]" in redacted

    def test_database_url_password_redaction(self):
        """Verify database credentials in connection strings are sanitized."""
        db_urls = [
            "postgresql+asyncpg://app_user:SuperSecretPassword123@db.prod.internal:5432/rag_assistant",
            "postgresql://postgres:my_admin_pass@localhost:5432/enterprise_rag",
        ]
        for url in db_urls:
            redacted = redact_string(url)
            assert "SuperSecretPassword123" not in redacted
            assert "my_admin_pass" not in redacted
            assert ":***@" in redacted

    def test_sensitive_dictionary_keys_redacted(self):
        """Verify dictionary keys matching sensitive patterns have their values replaced."""
        sensitive_dict = {
            "user_id": "usr-123",
            "password": "PlaintextPassword!",
            "api_key": "raw_secret_key_456",
            "access_token": "token_val_789",
            "client_secret": "top_secret_cred",
            "authorization": "Bearer xyz123",
            "nested": {
                "db_password": "nested_db_pass",
                "normal_field": "public_data",
            },
        }
        sanitized = redact_sensitive_data(sensitive_dict)

        assert sanitized["user_id"] == "usr-123"
        assert sanitized["password"] == "[REDACTED]"
        assert sanitized["api_key"] == "[REDACTED]"
        assert sanitized["access_token"] == "[REDACTED]"
        assert sanitized["client_secret"] == "[REDACTED]"
        assert sanitized["authorization"] == "[REDACTED]"
        assert sanitized["nested"]["db_password"] == "[REDACTED]"
        assert sanitized["nested"]["normal_field"] == "public_data"

    def test_vector_embedding_redaction(self):
        """Verify large float embedding vectors are truncated and masked to prevent data leakage."""
        raw_vector = [0.0521] * 384
        assert is_vector_list(raw_vector) is True

        sanitized = redact_sensitive_data({"chunk_id": "c1", "embedding": raw_vector})
        assert "embedding" in sanitized
        # The vector must not be emitted as 384 raw floats in structured logs
        assert sanitized["embedding"] == "<redacted_vector: 384 dimensions>"

    def test_is_sensitive_key_detection(self):
        """Verify key name sensitivity detection."""
        sensitive_keys = [
            "password", "PASSWD", "apiKey", "api_key", "secret_token",
            "bearer_token", "access_token", "authorization", "client_secret"
        ]
        for k in sensitive_keys:
            assert is_sensitive_key(k) is True

        benign_keys = ["query", "filename", "latency_ms", "chunk_index", "page_number", "status"]
        for k in benign_keys:
            assert is_sensitive_key(k) is False
