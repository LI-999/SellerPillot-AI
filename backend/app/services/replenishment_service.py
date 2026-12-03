"""Replenishment orchestration, persistence, and plan status lifecycle service."""

from datetime import datetime
import math

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError, ValidationAppError
from app.models.base import utc_now
from app.models.inventory import AmazonInventory
from app.models.product import AmazonProduct
from app.models.replenishment import ReplenishmentPlan
from app.schemas.replenishment import (
    ReplenishmentCalculateResult,
    ReplenishmentPlanListResponse,
    ReplenishmentPlanRead,
    ReplenishmentSummaryRead,
)
from app.services.analytics_service import get_sku_sales_map, resolve_date_window
from app.services.replenishment_engine import calculate_sku_replenishment
from app.services.store_service import get_store_by_id


def _to_plan_read(plan: ReplenishmentPlan, title: str | None = None) -> ReplenishmentPlanRead:
    return ReplenishmentPlanRead(
        id=plan.id,
        store_id=plan.store_id,
        sku=plan.sku,
        asin=plan.asin,
        title=title,
        lead_time_days=plan.lead_time_days,
        safety_stock_days=plan.safety_stock_days,
        sales_30d=plan.sales_30d,
        daily_sales=plan.daily_sales,
        fulfillable_qty=plan.fulfillable_qty,
        eligible_inbound_qty=plan.eligible_inbound_qty,
        target_stock=plan.target_stock,
        recommended_qty=plan.recommended_qty,
        status=plan.status,  # type: ignore[arg-type]
        calculation_snapshot=plan.calculation_snapshot,
        generated_at=plan.generated_at,
    )


def calculate_and_save_plans(
    db: Session,
    store_id: int,
    *,
    sku: str | None = None,
    lead_time_days: int | None = None,
    safety_stock_days: int | None = None,
    persist: bool = True,
    as_of: datetime | None = None,
) -> ReplenishmentCalculateResult:
    """Compute deterministic replenishment recommendations for one SKU or the store."""
    store = get_store_by_id(db, store_id)
    if store is None:
        raise NotFoundError("店铺不存在")

    eff_lead = lead_time_days if lead_time_days is not None else store.default_lead_time_days
    eff_safety = (
        safety_stock_days if safety_stock_days is not None else store.default_safety_stock_days
    )
    if not (1 <= eff_lead <= 180):
        raise ValidationAppError("采购周期天数必须在 1 到 180 之间")
    if not (0 <= eff_safety <= 90):
        raise ValidationAppError("安全库存天数必须在 0 到 90 之间")

    prod_query = select(AmazonProduct).where(AmazonProduct.store_id == store_id)
    if sku is not None:
        prod_query = prod_query.where(AmazonProduct.sku == sku.strip())
    products = db.scalars(prod_query.order_by(AmazonProduct.sku.asc())).all()
    if sku is not None and not products:
        raise NotFoundError(f"未找到 SKU: {sku}")

    inv_rows = db.scalars(
        select(AmazonInventory).where(AmazonInventory.store_id == store_id)
    ).all()
    inv_by_sku = {inv.sku: inv for inv in inv_rows}

    _, _, start_utc, end_utc_exclusive = resolve_date_window(days=30, as_of=as_of)
    sales_map = get_sku_sales_map(
        db,
        store_id,
        start_utc=start_utc,
        end_utc_exclusive=end_utc_exclusive,
    )

    now = utc_now()
    skipped_insufficient = 0
    skipped_no_sales = 0
    result_plans: list[ReplenishmentPlanRead] = []

    for product in products:
        inv = inv_by_sku.get(product.sku)
        sales_30d, _ = sales_map.get(product.sku, (0, 0))
        calc = calculate_sku_replenishment(
            sku=product.sku,
            asin=product.asin,
            sales_30d=sales_30d,
            fulfillable_qty=inv.fulfillable_qty if inv is not None else None,
            inbound_eligible_qty=inv.inbound_eligible_qty if inv is not None else 0,
            lead_time_days=eff_lead,
            safety_stock_days=eff_safety,
        )

        if calc.skipped_reason == "INSUFFICIENT_DATA":
            skipped_insufficient += 1
            continue
        if calc.skipped_reason == "NO_RECENT_SALES":
            skipped_no_sales += 1
            if sku is None:
                continue

        if not persist:
            result_plans.append(
                ReplenishmentPlanRead(
                    id=0,
                    store_id=store_id,
                    sku=calc.sku,
                    asin=calc.asin,
                    title=product.title,
                    lead_time_days=calc.lead_time_days,
                    safety_stock_days=calc.safety_stock_days,
                    sales_30d=calc.sales_30d,
                    daily_sales=calc.daily_sales,
                    fulfillable_qty=calc.fulfillable_qty or 0,
                    eligible_inbound_qty=calc.eligible_inbound_qty,
                    target_stock=calc.target_stock,
                    recommended_qty=calc.recommended_qty,
                    status="PENDING",
                    calculation_snapshot=calc.calculation_snapshot,
                    generated_at=now,
                )
            )
            continue

        existing_pending = db.scalar(
            select(ReplenishmentPlan)
            .where(
                ReplenishmentPlan.store_id == store_id,
                ReplenishmentPlan.sku == calc.sku,
                ReplenishmentPlan.status == "PENDING",
            )
            .order_by(ReplenishmentPlan.id.desc())
            .limit(1)
        )
        if existing_pending is not None:
            plan = existing_pending
            plan.asin = calc.asin
            plan.lead_time_days = calc.lead_time_days
            plan.safety_stock_days = calc.safety_stock_days
            plan.sales_30d = calc.sales_30d
            plan.daily_sales = calc.daily_sales
            plan.fulfillable_qty = calc.fulfillable_qty or 0
            plan.eligible_inbound_qty = calc.eligible_inbound_qty
            plan.target_stock = calc.target_stock
            plan.recommended_qty = calc.recommended_qty
            plan.calculation_snapshot = calc.calculation_snapshot
            plan.generated_at = now
        else:
            plan = ReplenishmentPlan(
                store_id=store_id,
                sku=calc.sku,
                asin=calc.asin,
                lead_time_days=calc.lead_time_days,
                safety_stock_days=calc.safety_stock_days,
                sales_30d=calc.sales_30d,
                daily_sales=calc.daily_sales,
                fulfillable_qty=calc.fulfillable_qty or 0,
                eligible_inbound_qty=calc.eligible_inbound_qty,
                target_stock=calc.target_stock,
                recommended_qty=calc.recommended_qty,
                status="PENDING",
                calculation_snapshot=calc.calculation_snapshot,
                generated_at=now,
            )
            db.add(plan)
        db.flush()
        result_plans.append(_to_plan_read(plan, title=product.title))

    if persist:
        db.commit()
    result_plans.sort(key=lambda p: (-p.recommended_qty, p.sku))

    return ReplenishmentCalculateResult(
        generated_count=len(result_plans),
        skipped_insufficient_data=skipped_insufficient,
        skipped_no_recent_sales=skipped_no_sales,
        lead_time_days=eff_lead,
        safety_stock_days=eff_safety,
        plans=result_plans,
    )


def list_plans(
    db: Session,
    store_id: int,
    *,
    status: str | None = None,
    keyword: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> ReplenishmentPlanListResponse:
    """List persisted replenishment plans and store-wide plan summary."""
    all_plans = db.scalars(
        select(ReplenishmentPlan).where(ReplenishmentPlan.store_id == store_id)
    ).all()
    pending_count = sum(1 for p in all_plans if p.status == "PENDING")
    confirmed_count = sum(1 for p in all_plans if p.status == "CONFIRMED")
    ignored_count = sum(1 for p in all_plans if p.status == "IGNORED")
    pending_qty = sum(p.recommended_qty for p in all_plans if p.status == "PENDING")
    confirmed_qty = sum(p.recommended_qty for p in all_plans if p.status == "CONFIRMED")
    summary = ReplenishmentSummaryRead(
        pending_count=pending_count,
        confirmed_count=confirmed_count,
        ignored_count=ignored_count,
        pending_recommended_qty=pending_qty,
        confirmed_recommended_qty=confirmed_qty,
    )

    filters = [ReplenishmentPlan.store_id == store_id]
    if status and status.strip():
        filters.append(ReplenishmentPlan.status == status.strip().upper())
    if keyword and keyword.strip():
        like = f"%{keyword.strip()}%"
        filters.append(
            or_(
                ReplenishmentPlan.sku.ilike(like),
                ReplenishmentPlan.asin.ilike(like),
            )
        )

    total = int(db.scalar(select(func.count(ReplenishmentPlan.id)).where(*filters)) or 0)
    rows = db.scalars(
        select(ReplenishmentPlan)
        .where(*filters)
        .order_by(ReplenishmentPlan.recommended_qty.desc(), ReplenishmentPlan.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    products = db.scalars(
        select(AmazonProduct).where(AmazonProduct.store_id == store_id)
    ).all()
    title_by_sku = {p.sku: p.title for p in products}

    items = [_to_plan_read(p, title=title_by_sku.get(p.sku)) for p in rows]
    total_pages = math.ceil(total / page_size) if total > 0 else 0

    return ReplenishmentPlanListResponse(
        summary=summary,
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


def update_plan_status(
    db: Session,
    store_id: int,
    plan_id: int,
    new_status: str,
) -> ReplenishmentPlanRead:
    """Confirm or ignore a replenishment plan strictly belonging to ``store_id``."""
    plan = db.scalar(
        select(ReplenishmentPlan).where(
            ReplenishmentPlan.id == plan_id,
            ReplenishmentPlan.store_id == store_id,
        )
    )
    if plan is None:
        raise NotFoundError("补货计划不存在")

    plan.status = new_status
    db.commit()
    db.refresh(plan)

    product = db.scalar(
        select(AmazonProduct).where(
            AmazonProduct.store_id == store_id,
            AmazonProduct.sku == plan.sku,
        )
    )
    return _to_plan_read(plan, title=product.title if product else None)
