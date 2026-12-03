"""FBA replenishment calculation and plan workflow endpoints."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import AuthContext, get_current_context
from app.schemas.common import ApiResponse
from app.schemas.replenishment import (
    PlanStatusUpdate,
    ReplenishmentCalculateRequest,
    ReplenishmentCalculateResult,
    ReplenishmentPlanListResponse,
    ReplenishmentPlanRead,
)
from app.services.replenishment_service import (
    calculate_and_save_plans,
    list_plans,
    update_plan_status,
)

router = APIRouter(prefix="/replenishment", tags=["replenishment"])


@router.post(
    "/calculate",
    response_model=ApiResponse[ReplenishmentCalculateResult],
    summary="Calculate deterministic FBA replenishment plans",
)
def calculate_replenishment(
    payload: ReplenishmentCalculateRequest,
    ctx: AuthContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> ApiResponse[ReplenishmentCalculateResult]:
    """Calculate and persist replenishment plans for a single SKU or the whole store."""
    return ApiResponse(
        data=calculate_and_save_plans(
            db,
            ctx.store_id,
            sku=payload.sku,
            lead_time_days=payload.lead_time_days,
            safety_stock_days=payload.safety_stock_days,
        )
    )


@router.get(
    "/plans",
    response_model=ApiResponse[ReplenishmentPlanListResponse],
    summary="List replenishment plans",
)
def read_replenishment_plans(
    status: str | None = Query(default=None),
    keyword: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    ctx: AuthContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> ApiResponse[ReplenishmentPlanListResponse]:
    """Return store replenishment plans with calculation snapshots and summary."""
    return ApiResponse(
        data=list_plans(
            db,
            ctx.store_id,
            status=status,
            keyword=keyword,
            page=page,
            page_size=page_size,
        )
    )


@router.patch(
    "/plans/{plan_id}/status",
    response_model=ApiResponse[ReplenishmentPlanRead],
    summary="Confirm or ignore a replenishment plan",
)
def patch_plan_status(
    plan_id: int,
    payload: PlanStatusUpdate,
    ctx: AuthContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> ApiResponse[ReplenishmentPlanRead]:
    """Update replenishment plan status to CONFIRMED or IGNORED."""
    return ApiResponse(data=update_plan_status(db, ctx.store_id, plan_id, payload.status))
