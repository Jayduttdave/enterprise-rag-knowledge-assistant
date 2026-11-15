"""Production API authentication and identity abstractions."""

import hashlib
import hmac
from typing import List, Optional
from fastapi import Depends, Request, Security
from fastapi.security import APIKeyHeader
from pydantic import BaseModel, Field
from app.core.config import get_settings
from app.core.errors import AuthenticationRequiredError, AuthorizationFailedError
from app.core.logging import get_logger
from app.observability.events import EventName, log_event
from app.observability.metrics import metrics

logger = get_logger(__name__)

api_key_header_scheme = APIKeyHeader(name="X-API-Key", auto_error=False)


class AuthenticatedPrincipal(BaseModel):
    """Represents an authenticated client or user identity."""

    principal_id: str = Field(..., description="Unique opaque principal identifier")
    roles: List[str] = Field(default_factory=lambda: ["user"], description="Granted security roles")
    auth_method: str = Field(default="api_key", description="Authentication mechanism used")
    is_authenticated: bool = Field(default=True, description="True if credentials were authenticated")


class AuthenticationManager:
    """Manages API key validation, constant-time comparisons, and principal resolution."""

    def __init__(self):
        self._settings = get_settings()

    def _get_valid_api_keys(self) -> List[str]:
        return [k.strip() for k in self._settings.API_KEYS if k and k.strip()]

    def is_auth_enabled(self) -> bool:
        """Returns True if authentication is strictly enforced."""
        return bool(self._settings.AUTH_ENABLED)

    def validate_key(self, provided_key: Optional[str]) -> Optional[AuthenticatedPrincipal]:
        """
        Validate incoming API key with constant-time comparison.
        
        Returns AuthenticatedPrincipal on success, or raises AuthenticationRequiredError.
        """
        if not self.is_auth_enabled():
            return AuthenticatedPrincipal(
                principal_id="anonymous-dev-user",
                roles=["admin"],
                auth_method="none",
                is_authenticated=False,
            )

        if not provided_key or not provided_key.strip():
            metrics.auth_failures_total.inc()
            log_event(
                logger=logger,
                event_name=EventName.AUTHENTICATION_FAILED,
                message="Unauthenticated request attempted on protected route.",
                level=30,  # WARNING
                extra={"reason": "missing_header", "header_name": self._settings.API_KEY_HEADER},
            )
            raise AuthenticationRequiredError(
                message="Authentication required. Provide a valid 'X-API-Key' header.",
                details={"header_name": self._settings.API_KEY_HEADER},
            )

        clean_provided = provided_key.strip()
        valid_keys = self._get_valid_api_keys()

        # Secure constant-time comparison against all configured keys
        matched = False
        for valid_key in valid_keys:
            if hmac.compare_digest(clean_provided, valid_key):
                matched = True
                break

        if not matched:
            metrics.auth_failures_total.inc()
            # Mask key for safe logging (e.g., hash first 8 characters)
            key_hash = hashlib.sha256(clean_provided.encode()).hexdigest()[:8]
            log_event(
                logger=logger,
                event_name=EventName.AUTHENTICATION_FAILED,
                message=f"Invalid API key rejected [key_fingerprint={key_hash}]",
                level=30,  # WARNING
                extra={"reason": "invalid_key", "key_fingerprint": key_hash},
            )
            raise AuthenticationRequiredError(
                message="Invalid API key provided.",
                details={"header_name": self._settings.API_KEY_HEADER},
            )

        principal_id = f"key-{hashlib.sha256(clean_provided.encode()).hexdigest()[:12]}"
        return AuthenticatedPrincipal(
            principal_id=principal_id,
            roles=["user", "ingestion", "retrieval", "generation"],
            auth_method="api_key",
            is_authenticated=True,
        )


_auth_manager = AuthenticationManager()


def get_auth_manager() -> AuthenticationManager:
    return _auth_manager


async def require_authenticated_user(
    request: Request,
    api_key: Optional[str] = Security(api_key_header_scheme),
    auth_manager: AuthenticationManager = Depends(get_auth_manager),
) -> AuthenticatedPrincipal:
    """
    FastAPI security dependency enforcing authentication.
    
    If AUTH_ENABLED is False (development/testing default), passes through an anonymous principal.
    If AUTH_ENABLED is True, validates X-API-Key or Bearer token securely.
    """
    # Also check Authorization: Bearer <key> as standard fallback
    if not api_key:
        auth_header = request.headers.get("Authorization", "")
        if auth_header.lower().startswith("bearer "):
            api_key = auth_header[7:].strip()

    principal = auth_manager.validate_key(api_key)
    request.state.principal = principal
    return principal


async def optional_authenticated_user(
    request: Request,
    api_key: Optional[str] = Security(api_key_header_scheme),
    auth_manager: AuthenticationManager = Depends(get_auth_manager),
) -> Optional[AuthenticatedPrincipal]:
    """Optional authentication dependency that resolves principal if provided, but does not enforce."""
    if not api_key:
        auth_header = request.headers.get("Authorization", "")
        if auth_header.lower().startswith("bearer "):
            api_key = auth_header[7:].strip()

    if not api_key:
        return None

    try:
        return auth_manager.validate_key(api_key)
    except AuthenticationRequiredError:
        return None
