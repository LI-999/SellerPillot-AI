"""Schemas for sales analytics overview, daily trend, and top SKUs."""

from datetime import date
from decimal import Decimal

from pydantic import BaseModel


class OverviewMetrics(BaseModel):
    """Store KPI overview within a unified valid-order date window."""

    total_sales: Decimal
    total_orders: int
    active_products_count: int
    low_stock_count: int
    currency: str
    sync_mode: str
    start_date: date
    end_date: date


class TrendPoint(BaseModel):
    """Single day sales and order count point."""

    date: date
    sales_amount: Decimal
    order_count: int


class SalesTrendResponse(BaseModel):
    """Dense daily sales trend series."""

    start_date: date
    end_date: date
    currency: str
    points: list[TrendPoint]


class TopSkuItem(BaseModel):
    """Top-selling SKU ranking row."""

    sku: str
    asin: str
    title: str
    units_sold: int
    sales_amount: Decimal
    sales_share_pct: Decimal


class TopSkusResponse(BaseModel):
    """Top-selling SKUs payload."""

    start_date: date
    end_date: date
    total_sales: Decimal
    items: list[TopSkuItem]
