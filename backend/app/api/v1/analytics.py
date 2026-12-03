"""Sales analytics endpoints (overview, trend, top SKUs)."""

from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import AuthContext, get_current_context
from app.schemas.analytics import OverviewMetrics, SalesTrendResponse, TopSkusResponse
from app.schemas.common import ApiResponse
from app.services.analytics_service import (
    get_sales_overview,
    get_sales_trend,
    get_top_selling_skus,
)

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/overview", response_model=ApiResponse[OverviewMetrics], summary="Sales KPI overview")
def read_overview(
    days: int = Query(default=30, ge=1, le=365),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    ctx: AuthContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> ApiResponse[OverviewMetrics]:
    """Return store KPI overview within the selected date window."""
    return ApiResponse(
        data=get_sales_overview(
            db,
            ctx.store_id,
            days=days,
            start_date=start_date,
            end_date=end_date,
        )
    )


@router.get("/trend", response_model=ApiResponse[SalesTrendResponse], summary="Daily sales trend")
def read_trend(
    days: int = Query(default=30, ge=1, le=365),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    ctx: AuthContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> ApiResponse[SalesTrendResponse]:
    """Return dense daily sales and order trend."""
    return ApiResponse(
        data=get_sales_trend(
            db,
            ctx.store_id,
            days=days,
            start_date=start_date,
            end_date=end_date,
        )
    )


@router.get("/top-skus", response_model=ApiResponse[TopSkusResponse], summary="Top selling SKUs")
def read_top_skus(
    days: int = Query(default=30, ge=1, le=365),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    limit: int = Query(default=10, ge=1, le=50),
    ctx: AuthContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> ApiResponse[TopSkusResponse]:
    """Return top-N SKUs ranked by valid units sold."""
    return ApiResponse(
        data=get_top_selling_skus(
            db,
            ctx.store_id,
            days=days,
            start_date=start_date,
            end_date=end_date,
            limit=limit,
        )
    )
