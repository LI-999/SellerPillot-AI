"""Store synchronization orchestration with idempotent MySQL/SQLite persistence."""

from datetime import datetime, timedelta, timezone
import logging
import math
from typing import Any

import redis
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.adapters.base import BaseAmazonAdapter
from app.adapters.mock_provider import MockAmazonAdapter
from app.adapters.sp_api_adapter import SpApiAmazonAdapter
from app.core.config import settings
from app.core.exceptions import NotFoundError, ValidationAppError
from app.core.security import decrypt_secret, redact_sensitive_text
from app.models.base import utc_now
from app.models.inventory import AmazonInventory
from app.models.order import AmazonOrder, AmazonOrderItem
from app.models.product import AmazonProduct
from app.models.store import AmazonStore
from app.models.sync_job import SyncJob
from app.schemas.common import PaginatedData
from app.schemas.sync import SyncJobRead
from app.services.store_service import get_store_by_id
from app.services.upsert import upsert_rows

logger = logging.getLogger(__name__)


def build_adapter_for_store(store: AmazonStore) -> BaseAmazonAdapter:
    """Instantiate Mock or SP-API adapter according to ``store.sync_mode``."""
    if store.sync_mode == "sp_api":
        if not store.encrypted_refresh_token:
            raise ValidationAppError("SP-API 模式缺少加密 Refresh Token")
        refresh_token = decrypt_secret(store.encrypted_refresh_token)
        redis_client: Any = None
        try:
            redis_client = redis.Redis.from_url(settings.REDIS_URL, socket_connect_timeout=2)
        except Exception:
            redis_client = None
        return SpApiAmazonAdapter(
            seller_id=store.seller_id,
            marketplace_id=store.marketplace_id,
            region=store.region,
            refresh_token=refresh_token,
            store_id=store.id,
            redis_client=redis_client,
        )
    return MockAmazonAdapter(currency=store.currency)


def create_sync_job(db: Session, store_id: int, job_type: str = "FULL") -> SyncJob:
    """Create a ``PENDING`` sync job row scoped to ``store_id``."""
    store = get_store_by_id(db, store_id)
    if store is None:
        raise NotFoundError("店铺不存在")

    job = SyncJob(
        store_id=store.id,
        sync_mode=store.sync_mode,
        job_type=job_type,
        status="PENDING",
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


def execute_sync_job(
    db: Session,
    job_id: int,
    *,
    adapter: BaseAmazonAdapter | None = None,
    lookback_days: int = 60,
) -> SyncJob:
    """Execute a sync job idempotently and update audit counters/status."""
    job = db.scalar(select(SyncJob).where(SyncJob.id == job_id))
    if job is None:
        raise NotFoundError("同步任务不存在")

    store = get_store_by_id(db, job.store_id)
    if store is None:
        raise NotFoundError("关联店铺不存在")

    job.status = "RUNNING"
    job.started_at = utc_now()
    job.error_message = None
    db.commit()

    active_adapter = adapter or build_adapter_for_store(store)
    now = utc_now()
    products_synced = 0
    orders_synced = 0
    inventory_synced = 0

    try:
        if job.job_type in {"FULL", "PRODUCTS"}:
            products = active_adapter.fetch_products()
            product_rows = [
                {
                    "store_id": store.id,
                    "sku": p.sku,
                    "asin": p.asin,
                    "title": p.title,
                    "category": p.category,
                    "price": p.price,
                    "status": p.status,
                    "created_at": now,
                    "updated_at": now,
                }
                for p in products
            ]
            products_synced = upsert_rows(
                db,
                AmazonProduct,
                product_rows,
                conflict_columns=("store_id", "sku"),
                update_columns=("asin", "title", "category", "price", "status", "updated_at"),
            )

        if job.job_type in {"FULL", "ORDERS"}:
            since = now - timedelta(days=lookback_days)
            orders = active_adapter.fetch_orders(since, now)
            order_rows = [
                {
                    "store_id": store.id,
                    "amazon_order_id": o.amazon_order_id,
                    "purchase_date": o.purchase_date.astimezone(timezone.utc),
                    "order_status": o.order_status,
                    "order_total": o.order_total,
                    "currency": o.currency,
                    "created_at": now,
                    "updated_at": now,
                }
                for o in orders
            ]
            orders_synced = upsert_rows(
                db,
                AmazonOrder,
                order_rows,
                conflict_columns=("store_id", "amazon_order_id"),
                update_columns=("purchase_date", "order_status", "order_total", "currency", "updated_at"),
            )

            if orders:
                amazon_ids = [o.amazon_order_id for o in orders]
                order_id_map: dict[str, int] = {}
                for idx in range(0, len(amazon_ids), 500):
                    chunk = amazon_ids[idx : idx + 500]
                    pairs = db.execute(
                        select(AmazonOrder.amazon_order_id, AmazonOrder.id).where(
                            AmazonOrder.store_id == store.id,
                            AmazonOrder.amazon_order_id.in_(chunk),
                        )
                    ).all()
                    for ext_id, pk_id in pairs:
                        order_id_map[ext_id] = pk_id

                item_rows: list[dict[str, Any]] = []
                for o in orders:
                    db_order_id = order_id_map.get(o.amazon_order_id)
                    if db_order_id is None:
                        continue
                    for item in o.items:
                        item_rows.append(
                            {
                                "store_id": store.id,
                                "order_id": db_order_id,
                                "amazon_order_item_id": item.amazon_order_item_id,
                                "sku": item.sku,
                                "asin": item.asin,
                                "quantity": item.quantity,
                                "item_price": item.item_price,
                                "created_at": now,
                                "updated_at": now,
                            }
                        )
                upsert_rows(
                    db,
                    AmazonOrderItem,
                    item_rows,
                    conflict_columns=("store_id", "amazon_order_item_id"),
                    update_columns=("order_id", "sku", "asin", "quantity", "item_price", "updated_at"),
                )

        if job.job_type in {"FULL", "INVENTORY"}:
            inventories = active_adapter.fetch_inventory()
            inv_rows = [
                {
                    "store_id": store.id,
                    "sku": inv.sku,
                    "asin": inv.asin,
                    "fulfillable_qty": inv.fulfillable_qty,
                    "reserved_qty": inv.reserved_qty,
                    "inbound_qty": inv.inbound_qty,
                    "inbound_eligible_qty": inv.inbound_eligible_qty,
                    "snapshot_at": inv.snapshot_at.astimezone(timezone.utc),
                    "created_at": now,
                    "updated_at": now,
                }
                for inv in inventories
            ]
            inventory_synced = upsert_rows(
                db,
                AmazonInventory,
                inv_rows,
                conflict_columns=("store_id", "sku"),
                update_columns=(
                    "asin",
                    "fulfillable_qty",
                    "reserved_qty",
                    "inbound_qty",
                    "inbound_eligible_qty",
                    "snapshot_at",
                    "updated_at",
                ),
            )

        store.last_synced_at = utc_now()
        job.products_synced = products_synced
        job.orders_synced = orders_synced
        job.inventory_synced = inventory_synced
        job.status = "SUCCESS"
        job.finished_at = utc_now()
        db.commit()
        db.refresh(job)
        return job
    except Exception as exc:
        db.rollback()
        failed_job = db.scalar(select(SyncJob).where(SyncJob.id == job_id))
        if failed_job is not None:
            failed_job.status = "FAILED"
            failed_job.error_message = redact_sensitive_text(f"{exc.__class__.__name__}: {exc}")[:2000]
            failed_job.finished_at = utc_now()
            db.commit()
            db.refresh(failed_job)
            return failed_job
        raise
    finally:
        close_fn = getattr(active_adapter, "close", None)
        if callable(close_fn):
            close_fn()


def list_sync_jobs(
    db: Session,
    store_id: int,
    *,
    page: int = 1,
    page_size: int = 20,
) -> PaginatedData[SyncJobRead]:
    """Return paginated sync history strictly filtered by ``store_id``."""
    total = int(
        db.scalar(select(func.count(SyncJob.id)).where(SyncJob.store_id == store_id)) or 0
    )
    rows = db.scalars(
        select(SyncJob)
        .where(SyncJob.store_id == store_id)
        .order_by(SyncJob.created_at.desc(), SyncJob.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    items = [SyncJobRead.model_validate(row) for row in rows]
    total_pages = math.ceil(total / page_size) if total > 0 else 0
    return PaginatedData(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )
