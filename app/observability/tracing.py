"""
Request correlation context and bounded in-memory trace buffer.

Provides:
- Async context variable propagation for X-Request-ID correlation.
- Bounded ring buffer recording safe operational execution traces for debugging.
- Tracing helpers allowing engineers to inspect the exact stage breakdown of any request.
"""

from collections import deque
import contextvars
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import threading
from typing import Any, Dict, List, Optional
from app.observability.redaction import redact_sensitive_data

# Async ContextVar for propagating request_id across coroutines and service calls
current_request_id: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar(
    "current_request_id", default=None
)


def get_current_request_id() -> Optional[str]:
    """Retrieve the current request correlation ID from context, if active."""
    return current_request_id.get()


def set_current_request_id(request_id: Optional[str]) -> None:
    """Set the current request correlation ID in context."""
    current_request_id.set(request_id)


@dataclass
class RequestTrace:
    """Safe, structured representation of an executed request lifecycle."""

    request_id: str
    method: str
    route: str
    status_code: int
    duration_ms: float
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    stage_latencies: Dict[str, float] = field(default_factory=dict)
    rag_metadata: Dict[str, Any] = field(default_factory=dict)
    error: Optional[Dict[str, Any]] = None

    def to_dict(self) -> Dict[str, Any]:
        """Convert trace to a safe dictionary with sensitive data redacted."""
        raw = asdict(self)
        return redact_sensitive_data(raw)


class TraceBuffer:
    """Thread-safe bounded circular buffer storing recent request traces."""

    def __init__(self, max_capacity: int = 100):
        self._max_capacity = max_capacity
        self._traces: deque[RequestTrace] = deque(maxlen=max_capacity)
        self._index: Dict[str, RequestTrace] = {}
        self._lock = threading.Lock()

    def record(self, trace: RequestTrace) -> None:
        """Record a completed or failed request trace."""
        with self._lock:
            # If buffer is full, remove oldest index key before append
            if len(self._traces) >= self._max_capacity and self._traces:
                oldest = self._traces[0]
                self._index.pop(oldest.request_id, None)

            self._traces.append(trace)
            self._index[trace.request_id] = trace

    def get_recent(self, limit: int = 50) -> List[Dict[str, Any]]:
        """Return the most recent request traces in reverse chronological order."""
        with self._lock:
            recent_list = list(self._traces)
        recent_list.reverse()
        return [t.to_dict() for t in recent_list[:limit]]

    def get_by_id(self, request_id: str) -> Optional[Dict[str, Any]]:
        """Look up a specific request trace by its correlation ID."""
        with self._lock:
            trace = self._index.get(request_id)
            return trace.to_dict() if trace else None

    def clear(self) -> None:
        """Clear the buffer (for test isolation)."""
        with self._lock:
            self._traces.clear()
            self._index.clear()


# Global trace buffer instance
trace_buffer = TraceBuffer(max_capacity=100)

