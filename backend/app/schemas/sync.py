"""Schemas for data synchronization triggers and job history."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict


class SyncTriggerRequest(BaseModel):
    """Payload to trigger an asynchronous store sync job."""

    job_type: Literal["FULL", "PRODUCTS", "ORDERS", "INVENTORY"] = "FULL"


class SyncTriggerResponse(BaseModel):
    """Created sync job metadata returned immediately after trigger."""

    job_id: int
    status: str
    sync_mode: str
    job_type: str
    celery_task_id: str | None = None


class SyncJobRead(BaseModel):
    """Synchronization job audit entry."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    store_id: int
    sync_mode: str
    job_type: str
    status: str
    celery_task_id: str | None = None
    products_synced: int
    orders_synced: int
    inventory_synced: int
    error_message: str | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    created_at: datetime
