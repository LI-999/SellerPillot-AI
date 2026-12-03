"""FBA inventory risk endpoints."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import AuthContext, get_current_context
from app.schemas.common import ApiResponse
from app.schemas.inventory import InventoryListResponse, RiskLevel
from app.services.inventory_service import list_inventory

router = APIRouter(prefix="/inventory", tags=["inventory"])


@router.get("", response_model=ApiResponse[InventoryListResponse], summary="List inventory with risk level")
def read_inventory(
    risk_level: RiskLevel | None = Query(default=None),
    keyword: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    ctx: AuthContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> ApiResponse[InventoryListResponse]:
    """Return store inventory summary and filtered risk list."""
    return ApiResponse(
        data=list_inventory(
            db,
            ctx.store_id,
            risk_level=risk_level,
            keyword=keyword,
            page=page,
            page_size=page_size,
        )
    )
