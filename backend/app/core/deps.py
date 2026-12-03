"""FastAPI request authentication and trusted ``store_id`` context injection."""

from dataclasses import dataclass

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.exceptions import AuthError
from app.core.security import decode_access_token
from app.services.store_service import get_store_by_id

_bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True, slots=True)
class AuthContext:
    """Verified caller identity and trusted store boundary."""

    username: str
    store_id: int


def get_current_context(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
) -> AuthContext:
    """Validate Bearer JWT and ensure the bound store exists."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AuthError("请先登录")

    payload = decode_access_token(credentials.credentials)
    username = str(payload.get("sub", ""))
    raw_store_id = payload.get("store_id")
    if not username or not isinstance(raw_store_id, int):
        raise AuthError("认证载荷无效")

    store = get_store_by_id(db, raw_store_id)
    if store is None:
        raise AuthError("关联店铺不存在或已失效")

    return AuthContext(username=username, store_id=store.id)
