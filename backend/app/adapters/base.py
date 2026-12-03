"""Standardized platform DTOs and abstract Amazon adapter contract."""

from abc import ABC, abstractmethod
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field


class ProductDTO(BaseModel):
    """Normalized catalog product fetched from an Amazon source."""

    sku: str
    asin: str
    title: str
    category: str | None = None
    price: Decimal = Field(ge=Decimal("0.00"))
    status: str = "ACTIVE"


class OrderItemDTO(BaseModel):
    """Normalized order line item where ``item_price`` is the unit price."""

    amazon_order_item_id: str
    sku: str
    asin: str
    quantity: int = Field(ge=0)
    item_price: Decimal = Field(ge=Decimal("0.00"))


class OrderDTO(BaseModel):
    """Normalized order header with line items."""

    amazon_order_id: str
    purchase_date: datetime
    order_status: str
    order_total: Decimal = Field(ge=Decimal("0.00"))
    currency: str = "USD"
    items: list[OrderItemDTO] = Field(default_factory=list)


class InventoryDTO(BaseModel):
    """Normalized FBA inventory snapshot."""

    sku: str
    asin: str
    fulfillable_qty: int = Field(ge=0)
    reserved_qty: int = Field(ge=0)
    inbound_qty: int = Field(ge=0)
    inbound_eligible_qty: int = Field(ge=0)
    snapshot_at: datetime


class BaseAmazonAdapter(ABC):
    """Unified interface implemented by Mock and SP-API providers."""

    @abstractmethod
    def fetch_products(self) -> list[ProductDTO]:
        """Fetch store catalog products."""

    @abstractmethod
    def fetch_orders(self, since: datetime, until: datetime) -> list[OrderDTO]:
        """Fetch orders within ``[since, until]`` UTC."""

    @abstractmethod
    def fetch_inventory(self) -> list[InventoryDTO]:
        """Fetch latest FBA inventory snapshots."""
