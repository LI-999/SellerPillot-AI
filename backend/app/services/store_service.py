"""Store management and default demo store initialization services."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError, ValidationAppError
from app.core.security import encrypt_secret
from app.models.store import AmazonStore
from app.schemas.store import StoreRead, StoreUpdate

DEFAULT_STORE_NAME = "SellerPilot US Demo"
DEFAULT_SELLER_ID = "MOCK-SELLER-US-001"
DEFAULT_MARKETPLACE_ID = "ATVPDKIKX0DER"


def get_store_by_id(db: Session, store_id: int) -> AmazonStore | None:
    """Return store by primary key or ``None``."""
    return db.scalar(select(AmazonStore).where(AmazonStore.id == store_id))


def get_or_create_default_store(db: Session) -> AmazonStore:
    """Ensure the default single-store demo record exists idempotently."""
    existing = db.scalar(
        select(AmazonStore).where(
            AmazonStore.seller_id == DEFAULT_SELLER_ID,
            AmazonStore.marketplace_id == DEFAULT_MARKETPLACE_ID,
        )
    )
    if existing is not None:
        return existing

    first_store = db.scalar(select(AmazonStore).order_by(AmazonStore.id.asc()).limit(1))
    if first_store is not None:
        return first_store

    store = AmazonStore(
        store_name=DEFAULT_STORE_NAME,
        seller_id=DEFAULT_SELLER_ID,
        marketplace_id=DEFAULT_MARKETPLACE_ID,
        region="NA",
        currency="USD",
        sync_mode="mock",
        default_lead_time_days=15,
        default_safety_stock_days=7,
    )
    db.add(store)
    db.commit()
    db.refresh(store)
    return store


def to_store_read(store: AmazonStore) -> StoreRead:
    """Convert ORM model to sanitized schema without exposing token ciphertext."""
    return StoreRead(
        id=store.id,
        store_name=store.store_name,
        seller_id=store.seller_id,
        marketplace_id=store.marketplace_id,
        region=store.region,
        currency=store.currency,
        sync_mode="sp_api" if store.sync_mode == "sp_api" else "mock",
        has_sp_api_token=bool(store.encrypted_refresh_token),
        default_lead_time_days=store.default_lead_time_days,
        default_safety_stock_days=store.default_safety_stock_days,
        last_synced_at=store.last_synced_at,
        created_at=store.created_at,
        updated_at=store.updated_at,
    )


def get_current_store_read(db: Session, store_id: int) -> StoreRead:
    """Fetch sanitized store view scoped to ``store_id``."""
    store = get_store_by_id(db, store_id)
    if store is None:
        raise NotFoundError("店铺不存在")
    return to_store_read(store)


def update_current_store(db: Session, store_id: int, payload: StoreUpdate) -> StoreRead:
    """Update allowed store settings and optionally encrypt a new SP-API refresh token."""
    store = get_store_by_id(db, store_id)
    if store is None:
        raise NotFoundError("店铺不存在")

    if payload.store_name is not None:
        store.store_name = payload.store_name.strip()
    if payload.refresh_token is not None:
        store.encrypted_refresh_token = encrypt_secret(payload.refresh_token.strip())
    if payload.sync_mode is not None:
        if payload.sync_mode == "sp_api" and not store.encrypted_refresh_token:
            raise ValidationAppError("切换至 sp_api 模式前需配置授权 Refresh Token")
        store.sync_mode = payload.sync_mode
    if payload.default_lead_time_days is not None:
        store.default_lead_time_days = payload.default_lead_time_days
    if payload.default_safety_stock_days is not None:
        store.default_safety_stock_days = payload.default_safety_stock_days

    db.commit()
    db.refresh(store)
    return to_store_read(store)
