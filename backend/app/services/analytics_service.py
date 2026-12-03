"""Sales analytics and catalog sales services using unified valid-order filtering."""

from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
import math

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError, ValidationAppError
from app.models.order import AmazonOrder, AmazonOrderItem
from app.models.product import AmazonProduct
from app.schemas.analytics import (
    OverviewMetrics,
    SalesTrendResponse,
    TopSkuItem,
    TopSkusResponse,
    TrendPoint,
)
from app.schemas.common import PaginatedData
from app.schemas.product import ProductListItem
from app.services.store_service import get_store_by_id

VALID_ORDER_STATUSES: tuple[str, ...] = ("Shipped", "Unshipped", "PartiallyShipped")


def resolve_date_window(
    *,
    days: int = 30,
    start_date: date | None = None,
    end_date: date | None = None,
    as_of: datetime | None = None,
) -> tuple[date, date, datetime, datetime]:
    """Resolve inclusive date bounds and UTC half-open query interval ``[start, end)``."""
    if (start_date is None) ^ (end_date is None):
        raise ValidationAppError("请同时提供开始日期和结束日期")

    if start_date is not None and end_date is not None:
        if start_date > end_date:
            raise ValidationAppError("开始日期不能晚于结束日期")
        if (end_date - start_date).days + 1 > 365:
            raise ValidationAppError("查询日期跨度不能超过 365 天")
        start_d, end_d = start_date, end_date
    else:
        if days < 1 or days > 365:
            raise ValidationAppError("查询天数必须在 1 到 365 之间")
        ref = (as_of or datetime.now(timezone.utc)).astimezone(timezone.utc)
        end_d = ref.date()
        start_d = end_d - timedelta(days=days - 1)

    start_utc = datetime.combine(start_d, time.min, tzinfo=timezone.utc)
    end_utc_exclusive = datetime.combine(end_d + timedelta(days=1), time.min, tzinfo=timezone.utc)
    return start_d, end_d, start_utc, end_utc_exclusive


def get_sku_sales_map(
    db: Session,
    store_id: int,
    *,
    start_utc: datetime,
    end_utc_exclusive: datetime,
) -> dict[str, tuple[int, Decimal]]:
    """Return ``{sku: (units_sold, sales_amount)}`` for valid orders in ``[start_utc, end_utc)``."""
    line_amount = AmazonOrderItem.item_price * AmazonOrderItem.quantity
    stmt = (
        select(
            AmazonOrderItem.sku,
            func.coalesce(func.sum(AmazonOrderItem.quantity), 0),
            func.coalesce(func.sum(line_amount), 0),
        )
        .join(AmazonOrder, AmazonOrder.id == AmazonOrderItem.order_id)
        .where(
            AmazonOrder.store_id == store_id,
            AmazonOrder.order_status.in_(VALID_ORDER_STATUSES),
            AmazonOrder.purchase_date >= start_utc,
            AmazonOrder.purchase_date < end_utc_exclusive,
        )
        .group_by(AmazonOrderItem.sku)
    )
    rows = db.execute(stmt).all()
    result: dict[str, tuple[int, Decimal]] = {}
    for sku, qty, amount in rows:
        result[str(sku)] = (int(qty or 0), Decimal(str(amount or "0.00")).quantize(Decimal("0.01")))
    return result


def get_sales_overview(
    db: Session,
    store_id: int,
    *,
    days: int = 30,
    start_date: date | None = None,
    end_date: date | None = None,
    as_of: datetime | None = None,
) -> OverviewMetrics:
    """Compute top-level KPI metrics consistent with SKU breakdown and inventory alerts."""
    store = get_store_by_id(db, store_id)
    if store is None:
        raise NotFoundError("店铺不存在")

    start_d, end_d, start_utc, end_utc_exclusive = resolve_date_window(
        days=days,
        start_date=start_date,
        end_date=end_date,
        as_of=as_of,
    )

    line_amount = AmazonOrderItem.item_price * AmazonOrderItem.quantity
    raw_total_sales = db.scalar(
        select(func.coalesce(func.sum(line_amount), 0))
        .join(AmazonOrder, AmazonOrder.id == AmazonOrderItem.order_id)
        .where(
            AmazonOrder.store_id == store_id,
            AmazonOrder.order_status.in_(VALID_ORDER_STATUSES),
            AmazonOrder.purchase_date >= start_utc,
            AmazonOrder.purchase_date < end_utc_exclusive,
        )
    )
    total_sales = Decimal(str(raw_total_sales or "0.00")).quantize(Decimal("0.01"))

    total_orders = int(
        db.scalar(
            select(func.count(func.distinct(AmazonOrder.id))).where(
                AmazonOrder.store_id == store_id,
                AmazonOrder.order_status.in_(VALID_ORDER_STATUSES),
                AmazonOrder.purchase_date >= start_utc,
                AmazonOrder.purchase_date < end_utc_exclusive,
            )
        )
        or 0
    )

    active_products_count = int(
        db.scalar(
            select(func.count(AmazonProduct.id)).where(
                AmazonProduct.store_id == store_id,
                AmazonProduct.status == "ACTIVE",
            )
        )
        or 0
    )

    from app.services.inventory_service import get_inventory_summary

    inv_summary = get_inventory_summary(db, store_id, as_of=as_of)
    low_stock_count = inv_summary.high_risk_count + inv_summary.medium_risk_count

    return OverviewMetrics(
        total_sales=total_sales,
        total_orders=total_orders,
        active_products_count=active_products_count,
        low_stock_count=low_stock_count,
        currency=store.currency,
        sync_mode=store.sync_mode,
        start_date=start_d,
        end_date=end_d,
    )


def get_sales_trend(
    db: Session,
    store_id: int,
    *,
    days: int = 30,
    start_date: date | None = None,
    end_date: date | None = None,
    as_of: datetime | None = None,
) -> SalesTrendResponse:
    """Return dense daily sales and order trend with zero-filled empty days."""
    store = get_store_by_id(db, store_id)
    if store is None:
        raise NotFoundError("店铺不存在")

    start_d, end_d, start_utc, end_utc_exclusive = resolve_date_window(
        days=days,
        start_date=start_date,
        end_date=end_date,
        as_of=as_of,
    )

    day_expr = func.date(AmazonOrder.purchase_date)
    line_amount = AmazonOrderItem.item_price * AmazonOrderItem.quantity

    sales_rows = db.execute(
        select(day_expr, func.coalesce(func.sum(line_amount), 0))
        .join(AmazonOrder, AmazonOrder.id == AmazonOrderItem.order_id)
        .where(
            AmazonOrder.store_id == store_id,
            AmazonOrder.order_status.in_(VALID_ORDER_STATUSES),
            AmazonOrder.purchase_date >= start_utc,
            AmazonOrder.purchase_date < end_utc_exclusive,
        )
        .group_by(day_expr)
    ).all()

    order_rows = db.execute(
        select(day_expr, func.count(func.distinct(AmazonOrder.id)))
        .where(
            AmazonOrder.store_id == store_id,
            AmazonOrder.order_status.in_(VALID_ORDER_STATUSES),
            AmazonOrder.purchase_date >= start_utc,
            AmazonOrder.purchase_date < end_utc_exclusive,
        )
        .group_by(day_expr)
    ).all()

    sales_by_day: dict[date, Decimal] = {}
    for raw_day, raw_amt in sales_rows:
        parsed_day = raw_day if isinstance(raw_day, date) else date.fromisoformat(str(raw_day))
        sales_by_day[parsed_day] = Decimal(str(raw_amt or "0.00")).quantize(Decimal("0.01"))

    orders_by_day: dict[date, int] = {}
    for raw_day, raw_cnt in order_rows:
        parsed_day = raw_day if isinstance(raw_day, date) else date.fromisoformat(str(raw_day))
        orders_by_day[parsed_day] = int(raw_cnt or 0)

    points: list[TrendPoint] = []
    cursor = start_d
    while cursor <= end_d:
        points.append(
            TrendPoint(
                date=cursor,
                sales_amount=sales_by_day.get(cursor, Decimal("0.00")),
                order_count=orders_by_day.get(cursor, 0),
            )
        )
        cursor += timedelta(days=1)

    return SalesTrendResponse(
        start_date=start_d,
        end_date=end_d,
        currency=store.currency,
        points=points,
    )


def get_top_selling_skus(
    db: Session,
    store_id: int,
    *,
    days: int = 30,
    start_date: date | None = None,
    end_date: date | None = None,
    limit: int = 10,
    as_of: datetime | None = None,
) -> TopSkusResponse:
    """Return top-N SKUs ranked by units sold within the valid-order window."""
    start_d, end_d, start_utc, end_utc_exclusive = resolve_date_window(
        days=days,
        start_date=start_date,
        end_date=end_date,
        as_of=as_of,
    )

    sales_map = get_sku_sales_map(
        db,
        store_id,
        start_utc=start_utc,
        end_utc_exclusive=end_utc_exclusive,
    )
    total_sales = sum((amt for _, amt in sales_map.values()), Decimal("0.00")).quantize(
        Decimal("0.01")
    )

    products = db.scalars(
        select(AmazonProduct).where(AmazonProduct.store_id == store_id)
    ).all()
    product_by_sku = {p.sku: p for p in products}

    ranked: list[TopSkuItem] = []
    for sku, (units, amt) in sales_map.items():
        product = product_by_sku.get(sku)
        share_pct = (
            (amt / total_sales * Decimal("100")).quantize(Decimal("0.01"))
            if total_sales > Decimal("0.00")
            else Decimal("0.00")
        )
        ranked.append(
            TopSkuItem(
                sku=sku,
                asin=product.asin if product else "",
                title=product.title if product else sku,
                units_sold=units,
                sales_amount=amt,
                sales_share_pct=share_pct,
            )
        )

    ranked.sort(key=lambda item: (-item.units_sold, -item.sales_amount, item.sku))
    return TopSkusResponse(
        start_date=start_d,
        end_date=end_d,
        total_sales=total_sales,
        items=ranked[:limit],
    )


def list_products_with_sales(
    db: Session,
    store_id: int,
    *,
    keyword: str | None = None,
    days: int = 30,
    start_date: date | None = None,
    end_date: date | None = None,
    page: int = 1,
    page_size: int = 20,
    as_of: datetime | None = None,
) -> PaginatedData[ProductListItem]:
    """List store catalog products enriched with window sales."""
    _, _, start_utc, end_utc_exclusive = resolve_date_window(
        days=days,
        start_date=start_date,
        end_date=end_date,
        as_of=as_of,
    )
    sales_map = get_sku_sales_map(
        db,
        store_id,
        start_utc=start_utc,
        end_utc_exclusive=end_utc_exclusive,
    )

    filters = [AmazonProduct.store_id == store_id]
    if keyword and keyword.strip():
        like = f"%{keyword.strip()}%"
        filters.append(
            or_(
                AmazonProduct.sku.ilike(like),
                AmazonProduct.asin.ilike(like),
                AmazonProduct.title.ilike(like),
            )
        )

    total = int(db.scalar(select(func.count(AmazonProduct.id)).where(*filters)) or 0)
    rows = db.scalars(
        select(AmazonProduct)
        .where(*filters)
        .order_by(AmazonProduct.id.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    items: list[ProductListItem] = []
    for p in rows:
        units, amt = sales_map.get(p.sku, (0, Decimal("0.00")))
        items.append(
            ProductListItem(
                id=p.id,
                sku=p.sku,
                asin=p.asin,
                title=p.title,
                category=p.category,
                price=Decimal(str(p.price)).quantize(Decimal("0.01")),
                status=p.status,
                units_sold=units,
                sales_amount=amt,
            )
        )

    total_pages = math.ceil(total / page_size) if total > 0 else 0
    return PaginatedData(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )
