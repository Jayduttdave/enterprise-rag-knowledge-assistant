"""Shared common Pydantic models."""

from typing import Any, Dict, Generic, List, Optional, TypeVar
from pydantic import BaseModel, Field

DataT = TypeVar("DataT")


class APIResponse(BaseModel, Generic[DataT]):
    """Standard unified API response envelope."""

    success: bool = True
    data: Optional[DataT] = None
    message: Optional[str] = None
    meta: Optional[Dict[str, Any]] = Field(default_factory=dict)


class PaginationMeta(BaseModel):
    """Standard pagination metadata."""

    total: int = Field(..., description="Total items matching criteria")
    limit: int = Field(..., description="Requested maximum limit per page")
    offset: int = Field(..., description="Number of skipped items")
    page: int = Field(..., description="1-indexed page number")
    page_size: int = Field(..., description="Actual number of items in current page")
    has_more: bool = Field(..., description="Whether more items exist beyond current page")


class PaginatedResponse(BaseModel, Generic[DataT]):
    """Standard paginated collection response envelope."""

    data: List[DataT] = Field(default_factory=list, description="List of items for current page")
    meta: PaginationMeta = Field(..., description="Pagination metadata")


class ErrorDetail(BaseModel):
    """Detailed error object representation conforming to production REST schema."""

    code: str = Field(default="INTERNAL_ERROR", description="Machine-readable uppercase error code")
    message: str = Field(..., description="Human-readable safe error message")
    details: Dict[str, Any] = Field(default_factory=dict, description="Contextual error details")
    type: Optional[str] = Field(None, description="Exception class identifier")


class ErrorResponse(BaseModel):
    """Standard unified API error response envelope."""

    success: bool = False
    error: ErrorDetail
    meta: Dict[str, Any] = Field(default_factory=dict, description="Metadata including correlation request ID")


