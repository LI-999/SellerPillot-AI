"""Schemas for product catalog list with sales metrics."""

from decimal import Decimal

from pydantic import BaseModel, ConfigDict


class ProductListItem(BaseModel):
    """Catalog product enriched with valid sales in the selected window."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    sku: str
    asin: str
    title: str
    category: str | None = None
    price: Decimal
    status: str
    units_sold: int = 0
    sales_amount: Decimal = Decimal("0.00")
