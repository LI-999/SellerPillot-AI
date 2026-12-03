"""Product catalog endpoints."""

from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import AuthContext, get_current_context
from app.schemas.common import ApiResponse, PaginatedData
from app.schemas.product import ProductListItem
from app.services.analytics_service import list_products_with_sales

router = APIRouter(prefix="/products", tags=["products"])


@router.get("", response_model=ApiResponse[PaginatedData[ProductListItem]], summary="List catalog products")
def read_products(
    keyword: str | None = Query(default=None),
    days: int = Query(default=30, ge=1, le=365),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    ctx: AuthContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> ApiResponse[PaginatedData[ProductListItem]]:
    """List store products with valid sales metrics in the selected window."""
    return ApiResponse(
        data=list_products_with_sales(
            db,
            ctx.store_id,
            keyword=keyword,
            days=days,
            start_date=start_date,
            end_date=end_date,
            page=page,
            page_size=page_size,
        )
    )
