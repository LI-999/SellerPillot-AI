"""Schemas for FBA replenishment calculation and plan management."""

from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class ReplenishmentCalculateRequest(BaseModel):
    """Request to compute replenishment plans for one SKU or the entire store."""

    sku: str | None = Field(default=None, min_length=1, max_length=64)
    lead_time_days: int | None = Field(default=None, ge=1, le=180)
    safety_stock_days: int | None = Field(default=None, ge=0, le=90)


class ReplenishmentPlanRead(BaseModel):
    """Persisted replenishment plan with deterministic calculation snapshot."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    store_id: int
    sku: str
    asin: str
    title: str | None = None
    lead_time_days: int
    safety_stock_days: int
    sales_30d: int
    daily_sales: Decimal
    fulfillable_qty: int
    eligible_inbound_qty: int
    target_stock: Decimal
    recommended_qty: int
    status: Literal["PENDING", "CONFIRMED", "IGNORED"]
    calculation_snapshot: dict[str, Any]
    generated_at: datetime


class ReplenishmentCalculateResult(BaseModel):
    """Summary returned after running the deterministic replenishment engine."""

    generated_count: int
    skipped_insufficient_data: int
    skipped_no_recent_sales: int
    lead_time_days: int
    safety_stock_days: int
    plans: list[ReplenishmentPlanRead]


class ReplenishmentSummaryRead(BaseModel):
    """Aggregate replenishment plan counts and quantities."""

    pending_count: int
    confirmed_count: int
    ignored_count: int
    pending_recommended_qty: int
    confirmed_recommended_qty: int


class ReplenishmentPlanListResponse(BaseModel):
    """Paginated replenishment plans plus summary counters."""

    summary: ReplenishmentSummaryRead
    items: list[ReplenishmentPlanRead]
    total: int
    page: int
    page_size: int
    total_pages: int


class PlanStatusUpdate(BaseModel):
    """Allowed status transition for a replenishment plan."""

    status: Literal["CONFIRMED", "IGNORED"]
