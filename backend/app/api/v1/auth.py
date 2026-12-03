"""Authentication endpoints (demo login and current user profile)."""

import hmac

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.deps import AuthContext, get_current_context
from app.core.exceptions import AuthError
from app.core.security import create_access_token
from app.schemas.auth import LoginRequest, LoginUser, MeResponse, TokenResponse
from app.schemas.common import ApiResponse
from app.services.store_service import get_or_create_default_store, get_store_by_id

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=ApiResponse[TokenResponse], summary="Demo account login")
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> ApiResponse[TokenResponse]:
    """Authenticate demo credentials and bind JWT to the active store."""
    user_ok = hmac.compare_digest(payload.username.strip(), settings.DEMO_USERNAME)
    pass_ok = hmac.compare_digest(payload.password, settings.DEMO_PASSWORD)
    if not (user_ok and pass_ok):
        raise AuthError("用户名或密码错误")

    store = get_or_create_default_store(db)
    token, expires_in = create_access_token(username=settings.DEMO_USERNAME, store_id=store.id)
    return ApiResponse(
        data=TokenResponse(
            access_token=token,
            expires_in=expires_in,
            user=LoginUser(username=settings.DEMO_USERNAME, store_id=store.id),
        )
    )


@router.get("/me", response_model=ApiResponse[MeResponse], summary="Current authenticated user")
def read_me(
    ctx: AuthContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> ApiResponse[MeResponse]:
    """Return current user and bound store metadata."""
    store = get_store_by_id(db, ctx.store_id)
    assert store is not None
    return ApiResponse(
        data=MeResponse(
            username=ctx.username,
            store_id=store.id,
            store_name=store.store_name,
            sync_mode=store.sync_mode,
        )
    )
