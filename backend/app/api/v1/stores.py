"""Current store configuration endpoints."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import AuthContext, get_current_context
from app.schemas.common import ApiResponse
from app.schemas.store import StoreRead, StoreUpdate
from app.services.store_service import get_current_store_read, update_current_store

router = APIRouter(prefix="/stores", tags=["stores"])


@router.get("/current", response_model=ApiResponse[StoreRead], summary="Get active store config")
def get_current_store(
    ctx: AuthContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> ApiResponse[StoreRead]:
    """Return sanitized configuration for the authenticated user's store."""
    return ApiResponse(data=get_current_store_read(db, ctx.store_id))


@router.put("/current", response_model=ApiResponse[StoreRead], summary="Update active store config")
def put_current_store(
    payload: StoreUpdate,
    ctx: AuthContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> ApiResponse[StoreRead]:
    """Update replenishment defaults, sync mode, or encrypted SP-API refresh token."""
    return ApiResponse(data=update_current_store(db, ctx.store_id, payload))
