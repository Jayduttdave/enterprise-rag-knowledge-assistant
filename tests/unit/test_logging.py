"""Unit tests for structured logging."""

import json
import logging
from app.core.logging import JSONLogFormatter, ConsoleLogFormatter


def test_json_log_formatter():
    """Verify JSON formatter emits valid JSON with expected fields."""
    formatter = JSONLogFormatter()
    record = logging.LogRecord(
        name="test_logger",
        level=logging.INFO,
        pathname="test_path.py",
        lineno=42,
        msg="Test logging message",
        args=(),
        exc_info=None,
    )
    record.request_id = "req-12345-abcde"

    output = formatter.format(record)
    parsed = json.loads(output)

    assert parsed["level"] == "INFO"
    assert parsed["logger"] == "test_logger"
    assert parsed["message"] == "Test logging message"
    assert parsed["request_id"] == "req-12345-abcde"
    assert "timestamp" in parsed


def test_console_log_formatter():
    """Verify console formatter produces human readable text."""
    formatter = ConsoleLogFormatter()
    record = logging.LogRecord(
        name="test_logger",
        level=logging.ERROR,
        pathname="test_path.py",
        lineno=10,
        msg="Test error event",
        args=(),
        exc_info=None,
    )
    output = formatter.format(record)
    assert "ERROR" in output
    assert "test_logger" in output
    assert "Test error event" in output

