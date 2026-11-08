"""Shared common Pydantic models."""

from typing import Any, Dict, Generic, Optional, TypeVar
from pydantic import BaseModel, Field

DataT = TypeVar("DataT")


class APIResponse(BaseModel, Generic[DataT]):
    """Standard unified API response envelope."""

    success: bool = True
    data: Optional[DataT] = None
    message: Optional[str] = None
    meta: Optional[Dict[str, Any]] = Field(default_factory=dict)


class ErrorDetail(BaseModel):
    """Detailed error object representation."""

    type: str
    message: str
    details: Dict[str, Any] = Field(default_factory=dict)


class ErrorResponse(BaseModel):
    """Standard unified API error response envelope."""

    success: bool = False
    error: ErrorDetail

