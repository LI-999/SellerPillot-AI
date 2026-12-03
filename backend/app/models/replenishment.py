"""ORM model for ``replenishment_plan``."""

from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import JSON, DateTime, ForeignKey, Index, Integer, Numeric, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import BIGINT_ID, TimestampMixin


class ReplenishmentPlan(TimestampMixin, Base):
    """Deterministic FBA replenishment recommendation with calculation snapshot."""

    __tablename__ = "replenishment_plan"
    __table_args__ = (
        Index("idx_replenishment_store_status_sku", "store_id", "status", "sku"),
    )

    store_id: Mapped[int] = mapped_column(
        BIGINT_ID,
        ForeignKey("amazon_store.id", ondelete="CASCADE"),
        nullable=False,
    )
    sku: Mapped[str] = mapped_column(String(64), nullable=False)
    asin: Mapped[str] = mapped_column(String(32), nullable=False)
    lead_time_days: Mapped[int] = mapped_column(Integer, nullable=False)
    safety_stock_days: Mapped[int] = mapped_column(Integer, nullable=False)
    sales_30d: Mapped[int] = mapped_column(Integer, nullable=False)
    daily_sales: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False)
    fulfillable_qty: Mapped[int] = mapped_column(Integer, nullable=False)
    eligible_inbound_qty: Mapped[int] = mapped_column(Integer, nullable=False)
    target_stock: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    recommended_qty: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="PENDING",
        server_default=text("'PENDING'"),
    )
    calculation_snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
