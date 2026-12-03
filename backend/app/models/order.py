"""ORM models for ``amazon_order`` and ``amazon_order_item``."""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import BIGINT_ID, TimestampMixin


class AmazonOrder(TimestampMixin, Base):
    """Amazon order header table."""

    __tablename__ = "amazon_order"
    __table_args__ = (
        UniqueConstraint("store_id", "amazon_order_id", name="uq_order_store_amazon_id"),
        Index("idx_order_store_date_status", "store_id", "purchase_date", "order_status"),
    )

    store_id: Mapped[int] = mapped_column(
        BIGINT_ID,
        ForeignKey("amazon_store.id", ondelete="CASCADE"),
        nullable=False,
    )
    amazon_order_id: Mapped[str] = mapped_column(String(64), nullable=False)
    purchase_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    order_status: Mapped[str] = mapped_column(String(32), nullable=False)
    order_total: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        nullable=False,
        default=Decimal("0.00"),
        server_default=text("0.00"),
    )
    currency: Mapped[str] = mapped_column(
        String(8),
        nullable=False,
        default="USD",
        server_default=text("'USD'"),
    )

    items: Mapped[list["AmazonOrderItem"]] = relationship(
        back_populates="order",
        cascade="all, delete-orphan",
    )


class AmazonOrderItem(TimestampMixin, Base):
    """Amazon order line item where ``item_price`` is the per-unit price."""

    __tablename__ = "amazon_order_item"
    __table_args__ = (
        UniqueConstraint("store_id", "amazon_order_item_id", name="uq_order_item_store_id"),
        Index("idx_order_item_store_sku", "store_id", "sku"),
        Index("idx_order_item_order_id", "order_id"),
        CheckConstraint("quantity >= 0", name="ck_order_item_quantity_non_negative"),
    )

    store_id: Mapped[int] = mapped_column(
        BIGINT_ID,
        ForeignKey("amazon_store.id", ondelete="CASCADE"),
        nullable=False,
    )
    order_id: Mapped[int] = mapped_column(
        BIGINT_ID,
        ForeignKey("amazon_order.id", ondelete="CASCADE"),
        nullable=False,
    )
    amazon_order_item_id: Mapped[str] = mapped_column(String(64), nullable=False)
    sku: Mapped[str] = mapped_column(String(64), nullable=False)
    asin: Mapped[str] = mapped_column(String(32), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    item_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)

    order: Mapped[AmazonOrder] = relationship(back_populates="items")
