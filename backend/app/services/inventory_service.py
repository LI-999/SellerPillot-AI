"""FBA inventory risk analysis and stockout alert service."""

from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
import math

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.inventory import AmazonInventory
from app.models.product import AmazonProduct
from app.schemas.inventory import (
    InventoryItemRead,
    InventoryListResponse,
    InventorySummaryRead,
    RiskLevel,
)
from app.services.analytics_service import get_sku_sales_map, resolve_date_window

_RISK_ORDER = {
    RiskLevel.HIGH: 0,
    RiskLevel.MEDIUM: 1,
    RiskLevel.INSUFFICIENT_DATA: 2,
    RiskLevel.NO_RECENT_SALES: 3,
    RiskLevel.LOW: 4,
}


def classify_inventory_risk(
    fulfillable_qty: int | None,
    sales_30d: int,
) -> tuple[RiskLevel, Decimal, float | None]:
    """Classify inventory risk using SPEC.md section 4.3 boundaries."""
    daily_sales = (Decimal(max(0, sales_30d)) / Decimal(30)).quantize(
        Decimal("0.0001"),
        rounding=ROUND_HALF_UP,
    )

    if fulfillable_qty is None:
        return RiskLevel.INSUFFICIENT_DATA, daily_sales, None

    if sales_30d <= 0:
        return RiskLevel.NO_RECENT_SALES, Decimal("0.0000"), None

    exact_daily = Decimal(sales_30d) / Decimal(30)
    days_of_supply = round(float(Decimal(fulfillable_qty) / exact_daily), 1)
    if days_of_supply <= 7.0:
        return RiskLevel.HIGH, daily_sales, days_of_supply
    if days_of_supply <= 15.0:
        return RiskLevel.MEDIUM, daily_sales, days_of_supply
    return RiskLevel.LOW, daily_sales, days_of_supply


def _build_store_inventory_items(
    db: Session,
    store_id: int,
    *,
    as_of: datetime | None = None,
) -> tuple[list[InventoryItemRead], InventorySummaryRead]:
    _, _, start_utc, end_utc_exclusive = resolve_date_window(days=30, as_of=as_of)
    sales_map = get_sku_sales_map(
        db,
        store_id,
        start_utc=start_utc,
        end_utc_exclusive=end_utc_exclusive,
    )

    products = db.scalars(
        select(AmazonProduct)
        .where(AmazonProduct.store_id == store_id)
        .order_by(AmazonProduct.sku.asc())
    ).all()
    inventories = db.scalars(
        select(AmazonInventory).where(AmazonInventory.store_id == store_id)
    ).all()
    inv_by_sku = {inv.sku: inv for inv in inventories}

    items: list[InventoryItemRead] = []
    counts = {level: 0 for level in RiskLevel}
    total_fulfillable = 0
    total_reserved = 0
    total_inbound = 0

    for product in products:
        inv = inv_by_sku.get(product.sku)
        sales_30d, _ = sales_map.get(product.sku, (0, Decimal("0.00")))
        fulfillable = inv.fulfillable_qty if inv is not None else None
        risk_level, daily_sales, days_of_supply = classify_inventory_risk(fulfillable, sales_30d)
        counts[risk_level] += 1

        if inv is not None:
            total_fulfillable += inv.fulfillable_qty
            total_reserved += inv.reserved_qty
            total_inbound += inv.inbound_qty

        items.append(
            InventoryItemRead(
                sku=product.sku,
                asin=product.asin,
                title=product.title,
                fulfillable_qty=inv.fulfillable_qty if inv else None,
                reserved_qty=inv.reserved_qty if inv else None,
                inbound_qty=inv.inbound_qty if inv else None,
                inbound_eligible_qty=inv.inbound_eligible_qty if inv else None,
                sales_30d=sales_30d,
                daily_sales=daily_sales,
                days_of_supply=days_of_supply,
                risk_level=risk_level,
                snapshot_at=inv.snapshot_at if inv else None,
            )
        )

    items.sort(
        key=lambda row: (
            _RISK_ORDER[row.risk_level],
            row.days_of_supply if row.days_of_supply is not None else float("inf"),
            row.sku,
        )
    )

    summary = InventorySummaryRead(
        total_skus=len(items),
        high_risk_count=counts[RiskLevel.HIGH],
        medium_risk_count=counts[RiskLevel.MEDIUM],
        low_risk_count=counts[RiskLevel.LOW],
        no_recent_sales_count=counts[RiskLevel.NO_RECENT_SALES],
        insufficient_data_count=counts[RiskLevel.INSUFFICIENT_DATA],
        total_fulfillable_qty=total_fulfillable,
        total_reserved_qty=total_reserved,
        total_inbound_qty=total_inbound,
    )
    return items, summary


def get_inventory_summary(
    db: Session,
    store_id: int,
    *,
    as_of: datetime | None = None,
) -> InventorySummaryRead:
    """Return store inventory risk distribution summary."""
    _, summary = _build_store_inventory_items(db, store_id, as_of=as_of)
    return summary


def list_inventory(
    db: Session,
    store_id: int,
    *,
    risk_level: RiskLevel | None = None,
    keyword: str | None = None,
    page: int = 1,
    page_size: int = 20,
    as_of: datetime | None = None,
) -> InventoryListResponse:
    """Return store inventory summary alongside filtered, paginated SKU items."""
    all_items, summary = _build_store_inventory_items(db, store_id, as_of=as_of)

    filtered = all_items
    if risk_level is not None:
        filtered = [item for item in filtered if item.risk_level == risk_level]
    if keyword and keyword.strip():
        kw = keyword.strip().lower()
        filtered = [
            item
            for item in filtered
            if kw in item.sku.lower() or kw in item.asin.lower() or kw in item.title.lower()
        ]

    total = len(filtered)
    start = (page - 1) * page_size
    paged = filtered[start : start + page_size]
    total_pages = math.ceil(total / page_size) if total > 0 else 0
    return InventoryListResponse(
        summary=summary,
        items=paged,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )
