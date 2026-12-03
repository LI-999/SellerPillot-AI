"""Authentication request and response schemas."""

from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    """Demo login payload."""

    username: str = Field(..., min_length=1, max_length=128)
    password: str = Field(..., min_length=1, max_length=128)


class LoginUser(BaseModel):
    """User summary returned alongside JWT."""

    username: str
    store_id: int


class TokenResponse(BaseModel):
    """JWT login response."""

    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: LoginUser


class MeResponse(BaseModel):
    """Current authenticated user and active store summary."""

    username: str
    store_id: int
    store_name: str
    sync_mode: str
