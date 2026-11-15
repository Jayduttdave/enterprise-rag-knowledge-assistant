"""Structured logging system supporting JSON and console outputs with automatic redaction."""

import json
import logging
import sys
from datetime import datetime, timezone
from typing import Any, Dict
from app.observability.redaction import redact_sensitive_data
from app.observability.tracing import get_current_request_id


class JSONLogFormatter(logging.Formatter):
    """Custom formatter producing clean, structured JSON log events with security redaction."""

    # Built-in logging record attributes to omit from arbitrary extras
    RESERVED_ATTRS = {
        "args", "asctime", "created", "exc_info", "exc_text", "filename", "funcName",
        "levelname", "levelno", "lineno", "module", "msecs", "message", "msg",
        "name", "pathname", "process", "processName", "relativeCreated", "stack_info",
        "thread", "threadName",
    }

    def format(self, record: logging.LogRecord) -> str:
        # Determine request correlation ID
        req_id = getattr(record, "request_id", None) or get_current_request_id()

        log_entry: Dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "service": "enterprise-rag-assistant",
            "logger": record.name,
            "event": getattr(record, "event", "application.log"),
            "message": record.getMessage(),
            "module": record.module,
            "line": record.lineno,
        }

        if req_id:
            log_entry["request_id"] = str(req_id)

        # Include custom context attributes if present
        if hasattr(record, "duration_ms"):
            log_entry["duration_ms"] = record.duration_ms
        if hasattr(record, "status_code"):
            log_entry["status_code"] = record.status_code
        if hasattr(record, "route"):
            log_entry["route"] = record.route
        if hasattr(record, "method"):
            log_entry["method"] = record.method
        if hasattr(record, "component"):
            log_entry["component"] = record.component

        # Capture any custom extra attributes passed to logger calls
        for attr, val in record.__dict__.items():
            if attr not in self.RESERVED_ATTRS and attr not in log_entry:
                log_entry[attr] = val

        if record.exc_info:
            log_entry["exception"] = self.formatException(record.exc_info)

        # Apply security-first redaction to the entire log dictionary
        sanitized_entry = redact_sensitive_data(log_entry)

        return json.dumps(sanitized_entry, default=str)


class ConsoleLogFormatter(logging.Formatter):
    """Human-friendly console log formatter with color highlights and safe redaction."""

    COLORS = {
        logging.DEBUG: "\033[36m",    # Cyan
        logging.INFO: "\033[32m",     # Green
        logging.WARNING: "\033[33m",  # Yellow
        logging.ERROR: "\033[31m",    # Red
        logging.CRITICAL: "\033[35m", # Magenta
    }
    RESET = "\033[0m"

    def format(self, record: logging.LogRecord) -> str:
        color = self.COLORS.get(record.levelno, self.RESET)
        time_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        req_id = getattr(record, "request_id", None) or get_current_request_id()
        event_tag = f"[evt:{record.event}] " if hasattr(record, "event") else ""
        req_tag = f"[req:{req_id}] " if req_id else ""
        prefix = f"{color}[{record.levelname:<8}]{self.RESET} {time_str} ({record.name}): {req_tag}{event_tag}"
        raw_msg = record.getMessage()
        sanitized_msg = redact_sensitive_data(raw_msg)
        msg = f"{prefix}{sanitized_msg}"
        if record.exc_info:
            msg += "\n" + self.formatException(record.exc_info)
        return msg


def setup_logging(log_level: str = "INFO", log_format: str = "json") -> logging.Logger:
    """Configure root logger with chosen log level and formatter."""
    root_logger = logging.getLogger()
    
    # Remove existing handlers to prevent duplicate outputs
    for handler in list(root_logger.handlers):
        root_logger.removeHandler(handler)

    handler = logging.StreamHandler(sys.stdout)
    if log_format.lower() == "json":
        handler.setFormatter(JSONLogFormatter())
    else:
        handler.setFormatter(ConsoleLogFormatter())

    root_logger.addHandler(handler)
    root_logger.setLevel(getattr(logging, log_level.upper(), logging.INFO))

    # Suppress overly verbose third-party loggers
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
    logging.getLogger("asyncio").setLevel(logging.WARNING)

    return root_logger


def get_logger(name: str) -> logging.Logger:
    """Obtain a namespaced logger instance."""
    return logging.getLogger(name)

