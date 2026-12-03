"""ORM model for ``sync_job``."""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import BIGINT_ID, TimestampMixin


class SyncJob(TimestampMixin, Base):
    """Audit log for asynchronous data synchronization jobs."""

    __tablename__ = "sync_job"
    __table_args__ = (
        Index("idx_sync_job_store_created", "store_id", "created_at"),
    )

    store_id: Mapped[int] = mapped_column(
        BIGINT_ID,
        ForeignKey("amazon_store.id", ondelete="CASCADE"),
        nullable=False,
    )
    sync_mode: Mapped[str] = mapped_column(String(16), nullable=False)
    job_type: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="FULL",
        server_default=text("'FULL'"),
    )
    status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="PENDING",
        server_default=text("'PENDING'"),
    )
    celery_task_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    products_synced: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=text("0"),
    )
    orders_synced: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=text("0"),
    )
    inventory_synced: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=text("0"),
    )
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
