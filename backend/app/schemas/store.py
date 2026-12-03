"""Store configuration schemas (redacting encrypted credentials)."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class StoreRead(BaseModel):
    """Sanitized store configuration view."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    store_name: str
    seller_id: str
    marketplace_id: str
    region: str
    currency: str
    sync_mode: Literal["mock", "sp_api"]
    has_sp_api_token: bool
    default_lead_time_days: int
    default_safety_stock_days: int
    last_synced_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class StoreUpdate(BaseModel):
    """Mutable store configuration fields."""

    store_name: str | None = Field(default=None, min_length=1, max_length=128)
    sync_mode: Literal["mock", "sp_api"] | None = None
    default_lead_time_days: int | None = Field(default=None, ge=1, le=180)
    default_safety_stock_days: int | None = Field(default=None, ge=0, le=90)
    refresh_token: str | None = Field(
        default=None,
        min_length=1,
        description="Optional plain LWA refresh token; encrypted with Fernet before persistence.",
    )
