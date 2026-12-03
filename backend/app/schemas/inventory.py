"""Schemas for FBA inventory overview and risk classification."""

from datetime import datetime
from decimal import Decimal
from enum import Enum

from pydantic import BaseModel


class RiskLevel(str, Enum):
    """Inventory stockout risk levels per SPEC.md section 4.3."""

    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"
    NO_RECENT_SALES = "NO_RECENT_SALES"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"


class InventorySummaryRead(BaseModel):
    """Aggregate inventory health breakdown for a store."""

    total_skus: int
    high_risk_count: int
    medium_risk_count: int
    low_risk_count: int
    no_recent_sales_count: int
    insufficient_data_count: int
    total_fulfillable_qty: int
    total_reserved_qty: int
    total_inbound_qty: int


class InventoryItemRead(BaseModel):
    """Per-SKU FBA inventory and calculated risk metrics."""

    sku: str
    asin: str
    title: str
    fulfillable_qty: int | None
    reserved_qty: int | None
    inbound_qty: int | None
    inbound_eligible_qty: int | None
    sales_30d: int
    daily_sales: Decimal
    days_of_supply: float | None
    risk_level: RiskLevel
    snapshot_at: datetime | None = None


class InventoryListResponse(BaseModel):
    """Combined inventory summary and paginated SKU list."""

    summary: InventorySummaryRead
    items: list[InventoryItemRead]
    total: int
    page: int
    page_size: int
    total_pages: int
