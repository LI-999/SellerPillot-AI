"""ORM model for ``agent_conversation``."""

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, DateTime, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import BIGINT_ID, TimestampMixin


class AgentConversation(TimestampMixin, Base):
    """Persisted AI operations assistant conversation and message history."""

    __tablename__ = "agent_conversation"
    __table_args__ = (
        UniqueConstraint("conversation_uuid", name="uq_agent_conv_uuid"),
        Index("idx_agent_conv_store_active", "store_id", "last_active_at"),
    )

    store_id: Mapped[int] = mapped_column(
        BIGINT_ID,
        ForeignKey("amazon_store.id", ondelete="CASCADE"),
        nullable=False,
    )
    conversation_uuid: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    messages_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    last_active_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
