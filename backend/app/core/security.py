"""Security helpers: JWT tokens, Fernet secret encryption, and log redaction."""

import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from cryptography.fernet import Fernet, InvalidToken

from app.core.config import settings
from app.core.exceptions import AuthError, ValidationAppError

JWT_ALGORITHM = "HS256"

_SENSITIVE_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"(Bearer\s+)[A-Za-z0-9\-._~+/]+=*", re.IGNORECASE), r"\1[REDACTED]"),
    (
        re.compile(
            r"((?:api_key|llm_api_key|access_token|refresh_token|client_secret|jwt_secret_key|password|authorization)\"?\s*[=:]\s*[\"']?)([^\"'\s,;]+)",
            re.IGNORECASE,
        ),
        r"\1[REDACTED]",
    ),
]


def redact_sensitive_text(text: str) -> str:
    """Mask tokens, API keys, and secrets inside log strings or error messages."""
    masked = text
    for pattern, replacement in _SENSITIVE_PATTERNS:
        masked = pattern.sub(replacement, masked)
    for secret in (settings.LLM_API_KEY, settings.JWT_SECRET_KEY, settings.ENCRYPTION_KEY):
        if secret and len(secret) >= 6 and secret in masked:
            masked = masked.replace(secret, "[REDACTED]")
    return masked


class SensitiveDataFilter(logging.Filter):
    """Logging filter that scrubs credentials before log records are emitted."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact_sensitive_text(record.msg)
        if record.args:
            if isinstance(record.args, tuple):
                record.args = tuple(
                    redact_sensitive_text(arg) if isinstance(arg, str) else arg
                    for arg in record.args
                )
            elif isinstance(record.args, dict):
                record.args = {
                    k: redact_sensitive_text(v) if isinstance(v, str) else v
                    for k, v in record.args.items()
                }
        return True


def install_log_redaction() -> None:
    """Attach :class:`SensitiveDataFilter` to root and uvicorn loggers idempotently."""
    for logger_name in ("", "uvicorn", "uvicorn.error", "uvicorn.access", "app"):
        target_logger = logging.getLogger(logger_name)
        if not any(isinstance(f, SensitiveDataFilter) for f in target_logger.filters):
            target_logger.addFilter(SensitiveDataFilter())


def _get_fernet() -> Fernet:
    return Fernet(settings.ENCRYPTION_KEY.encode("utf-8"))


def encrypt_secret(plain: str) -> str:
    """Encrypt a sensitive credential such as an SP-API refresh token."""
    return _get_fernet().encrypt(plain.encode("utf-8")).decode("utf-8")


def decrypt_secret(cipher: str) -> str:
    """Decrypt a Fernet-encrypted credential."""
    try:
        return _get_fernet().decrypt(cipher.encode("utf-8")).decode("utf-8")
    except InvalidToken as exc:
        raise ValidationAppError("凭据解密失败，请检查 ENCRYPTION_KEY 配置") from exc


def create_access_token(
    *,
    username: str,
    store_id: int,
    expires_minutes: int | None = None,
) -> tuple[str, int]:
    """Create a signed HS256 JWT carrying ``sub`` (username) and ``store_id``."""
    ttl_minutes = expires_minutes if expires_minutes is not None else settings.JWT_EXPIRE_MINUTES
    now = datetime.now(timezone.utc)
    expires_delta = timedelta(minutes=ttl_minutes)
    payload: dict[str, Any] = {
        "sub": username,
        "store_id": store_id,
        "iat": int(now.timestamp()),
        "exp": int((now + expires_delta).timestamp()),
    }
    token = jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=JWT_ALGORITHM)
    return token, int(expires_delta.total_seconds())


def decode_access_token(token: str) -> dict[str, Any]:
    """Decode and validate an HS256 JWT."""
    try:
        payload = jwt.decode(
            token,
            settings.JWT_SECRET_KEY,
            algorithms=[JWT_ALGORITHM],
            options={"require": ["sub", "store_id", "exp"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise AuthError("登录已过期，请重新登录") from exc
    except jwt.InvalidTokenError as exc:
        raise AuthError("无效的认证凭据") from exc
    return payload
