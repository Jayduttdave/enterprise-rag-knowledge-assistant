"""Tests for structured JSON logging and request correlation."""

import json
import logging
import pytest
from app.core.logging import JSONLogFormatter
from app.observability.events import EventName, log_event
from app.observability.tracing import current_request_id, set_current_request_id


def test_json_log_formatter_standard_fields():
    """Verify that JSONLogFormatter outputs all standard structured fields."""
    formatter = JSONLogFormatter()
    logger = logging.getLogger("test.logger")
    record = logger.makeRecord(
        name="test.logger",
        level=logging.INFO,
        fn="test_file.py",
        lno=42,
        msg="Test log message",
        args=(),
        exc_info=None,
    )
    record.event = EventName.REQUEST_STARTED
    record.route = "/api/v1/search"
    record.method = "POST"
    record.duration_ms = 45.2

    output = formatter.format(record)
    parsed = json.loads(output)

    assert parsed["service"] == "enterprise-rag-assistant"
    assert parsed["level"] == "INFO"
    assert parsed["logger"] == "test.logger"
    assert parsed["event"] == "request.started"
    assert parsed["message"] == "Test log message"
    assert parsed["route"] == "/api/v1/search"
    assert parsed["method"] == "POST"
    assert parsed["duration_ms"] == 45.2
    assert "timestamp" in parsed


def test_json_log_formatter_request_id_from_context():
    """Verify that request_id is automatically pulled from contextvar if not on record."""
    formatter = JSONLogFormatter()
    logger = logging.getLogger("test.logger")
    record = logger.makeRecord(
        name="test.logger",
        level=logging.INFO,
        fn="test_file.py",
        lno=10,
        msg="Contextual correlation test",
        args=(),
        exc_info=None,
    )

    # Set contextvar
    set_current_request_id("corr-ctx-998877")
    try:
        output = formatter.format(record)
        parsed = json.loads(output)
        assert parsed["request_id"] == "corr-ctx-998877"
    finally:
        set_current_request_id(None)


def test_json_log_formatter_redaction():
    """Verify that sensitive values in extra attributes or messages are redacted."""
    formatter = JSONLogFormatter()
    logger = logging.getLogger("test.logger")
    record = logger.makeRecord(
        name="test.logger",
        level=logging.WARNING,
        fn="test_file.py",
        lno=20,
        msg="Authentication failed for Bearer eyJsecret_token.payload.signature",
        args=(),
        exc_info=None,
    )
    record.password = "PlainTextPassword"
    record.api_key = "sk-secret1234567890123456"

    output = formatter.format(record)
    parsed = json.loads(output)

    assert "PlainTextPassword" not in output
    assert parsed["password"] == "[REDACTED]"
    assert parsed["api_key"] == "[REDACTED]"
    assert "Bearer [REDACTED]" in parsed["message"]


def test_log_event_helper():
    """Verify log_event helper attaches event_name and extra data."""
    test_logger = logging.getLogger("test.event.logger")
    test_logger.setLevel(logging.INFO)

    class CapturingHandler(logging.Handler):
        def __init__(self):
            super().__init__()
            self.records = []

        def emit(self, record):
            self.records.append(record)

    handler = CapturingHandler()
    formatter = JSONLogFormatter()
    handler.setFormatter(formatter)
    test_logger.addHandler(handler)

    try:
        set_current_request_id("req-event-123")
        log_event(
            logger=test_logger,
            event_name=EventName.RETRIEVAL_COMPLETED,
            message="Retrieval finished",
            level=logging.INFO,
            extra={"strategy": "hybrid", "results_count": 5},
        )

        assert len(handler.records) == 1
        rec = handler.records[0]
        output = formatter.format(rec)
        parsed = json.loads(output)

        assert parsed["event"] == EventName.RETRIEVAL_COMPLETED
        assert parsed["request_id"] == "req-event-123"
        assert parsed["strategy"] == "hybrid"
        assert parsed["results_count"] == 5
    finally:
        test_logger.removeHandler(handler)
        set_current_request_id(None)

