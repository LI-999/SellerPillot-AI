"""ORM model for ``amazon_store``."""

from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Integer, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import TimestampMixin


class AmazonStore(TimestampMixin, Base):
    """Amazon seller store configuration and sync credentials."""

    __tablename__ = "amazon_store"
    __table_args__ = (
        UniqueConstraint("seller_id", "marketplace_id", name="uq_store_seller_marketplace"),
        CheckConstraint(
            "default_lead_time_days BETWEEN 1 AND 180",
            name="ck_store_lead_time_range",
        ),
        CheckConstraint(
            "default_safety_stock_days BETWEEN 0 AND 90",
            name="ck_store_safety_stock_range",
        ),
    )

    store_name: Mapped[str] = mapped_column(String(128), nullable=False)
    seller_id: Mapped[str] = mapped_column(String(64), nullable=False)
    marketplace_id: Mapped[str] = mapped_column(String(32), nullable=False)
    region: Mapped[str] = mapped_column(String(16), nullable=False, default="NA")
    currency: Mapped[str] = mapped_column(
        String(8),
        nullable=False,
        default="USD",
        server_default=text("'USD'"),
    )
    sync_mode: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="mock",
        server_default=text("'mock'"),
    )
    encrypted_refresh_token: Mapped[str | None] = mapped_column(Text, nullable=True)
    default_lead_time_days: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=15,
        server_default=text("15"),
    )
    default_safety_stock_days: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=7,
        server_default=text("7"),
    )
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
