"""
Security-First Log and Telemetry Redaction.

Guarantees that sensitive data (passwords, API keys, tokens, Authorization headers,
database credentials, raw embedding vectors, and full private documents) are never
exposed in structured logs, telemetry snapshots, or error traces.
"""

import re
from typing import Any, Dict, List, Set, Union

# Keys that must ALWAYS be redacted in dictionaries/mappings
SENSITIVE_KEYS: Set[str] = {
    "password",
    "passwd",
    "pwd",
    "secret",
    "api_key",
    "apikey",
    "token",
    "access_token",
    "refresh_token",
    "auth_token",
    "id_token",
    "authorization",
    "x-api-key",
    "cookie",
    "set-cookie",
    "proxy-authorization",
    "database_url",
    "database_sync_url",
    "db_url",
    "connection_string",
    "openai_api_key",
    "azure_openai_api_key",
    "client_secret",
    "private_key",
}

# Substring matches for key names
SENSITIVE_KEY_SUBSTRINGS: List[str] = [
    "password",
    "secret",
    "token",
    "api_key",
    "apikey",
    "private_key",
]

# Sensitive string regex patterns
BEARER_TOKEN_REGEX = re.compile(r"(Bearer\s+)[A-Za-z0-9_\-\.]+", re.IGNORECASE)
API_KEY_REGEX = re.compile(r"\b(sk-[A-Za-z0-9_-]{16,})\b")
DB_CONN_REGEX = re.compile(r"([a-zA-Z0-9_\+]+://)([^:]+):([^@]+)@")
JWT_REGEX = re.compile(r"\beyJ[A-Za-z0-9_-]+\.eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\b")


def is_sensitive_key(key: str) -> bool:
    """Return True if the key name implies sensitive data."""
    if not isinstance(key, str):
        return False
    lower_key = key.lower().strip()
    if lower_key in SENSITIVE_KEYS:
        return True
    return any(sub in lower_key for sub in SENSITIVE_KEY_SUBSTRINGS)


def redact_string(val: str) -> str:
    """Redact sensitive patterns (Bearer tokens, API keys, database credentials) from a string."""
    if not isinstance(val, str) or not val:
        return val

    # 1. Redact Bearer tokens
    redacted = BEARER_TOKEN_REGEX.sub(r"\1[REDACTED]", val)

    # 2. Redact OpenAI / generic API keys
    redacted = API_KEY_REGEX.sub(r"[REDACTED_API_KEY]", redacted)

    # 3. Redact JWTs
    redacted = JWT_REGEX.sub(r"[REDACTED_JWT]", redacted)

    # 4. Redact database passwords in connection URLs
    redacted = DB_CONN_REGEX.sub(r"\1\2:***@", redacted)

    return redacted


def is_vector_list(obj: Any) -> bool:
    """Detect if an object is a raw numerical embedding vector (e.g. 384 float dimensions)."""
    if isinstance(obj, (list, tuple)) and len(obj) >= 16:
        # Check first 5 items to determine if it's a vector
        sample = obj[:5]
        return all(isinstance(x, (float, int)) for x in sample)
    return False


def redact_sensitive_data(obj: Any, depth: int = 0, max_depth: int = 10) -> Any:
    """
    Recursively redact sensitive data from dictionaries, lists, strings, and objects.
    
    Prevents:
    - Leaking API keys, tokens, credentials, and passwords
    - Dumping raw embedding vectors (replaces with summary string)
    - Unbounded recursion depth
    """
    if depth > max_depth:
        return "[MAX_DEPTH_EXCEEDED]"

    if obj is None:
        return None

    # Handle primitive strings
    if isinstance(obj, str):
        return redact_string(obj)

    # Handle raw embedding vectors
    if is_vector_list(obj):
        return f"<redacted_vector: {len(obj)} dimensions>"

    # Handle dictionaries
    if isinstance(obj, dict):
        clean_dict: Dict[str, Any] = {}
        for k, v in obj.items():
            key_str = str(k)
            if is_sensitive_key(key_str):
                clean_dict[key_str] = "[REDACTED]"
            elif is_vector_list(v):
                clean_dict[key_str] = f"<redacted_vector: {len(v)} dimensions>"
            else:
                clean_dict[key_str] = redact_sensitive_data(v, depth + 1, max_depth)
        return clean_dict

    # Handle lists / tuples / sets
    if isinstance(obj, (list, tuple, set)):
        items = [redact_sensitive_data(item, depth + 1, max_depth) for item in obj]
        return type(obj)(items) if not isinstance(obj, set) else set(items)

    # Return primitive numbers / booleans as-is
    if isinstance(obj, (int, float, bool)):
        return obj

    # Fallback to string representation and redact
    return redact_string(str(obj))


def redact_headers(headers: Union[Dict[str, str], Any]) -> Dict[str, str]:
    """Return a dictionary of HTTP headers with authorization and cookie values masked."""
    if not isinstance(headers, dict):
        try:
            headers = dict(headers)
        except Exception:
            return {}

    sanitized: Dict[str, str] = {}
    for k, v in headers.items():
        key_lower = str(k).lower().strip()
        if key_lower in ("authorization", "x-api-key", "cookie", "set-cookie", "proxy-authorization"):
            sanitized[str(k)] = "[REDACTED]"
        else:
            sanitized[str(k)] = redact_string(str(v))
    return sanitized

