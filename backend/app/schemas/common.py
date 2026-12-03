"""Shared response envelopes used by all REST endpoints."""

from typing import Generic, TypeVar

from pydantic import BaseModel, ConfigDict, Field

T = TypeVar("T")


class ApiResponse(BaseModel, Generic[T]):
    """Standard success envelope ``{"code": 0, "message": "ok", "data": ...}``."""

    model_config = ConfigDict(from_attributes=True)

    code: int = 0
    message: str = "ok"
    data: T | None = None


class PaginatedData(BaseModel, Generic[T]):
    """Pagination payload embedded in :class:`ApiResponse`."""

    model_config = ConfigDict(from_attributes=True)

    items: list[T] = Field(default_factory=list)
    total: int = Field(default=0, ge=0)
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1)
    total_pages: int = Field(default=0, ge=0)