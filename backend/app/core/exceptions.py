"""Application error hierarchy rendered by the global exception handlers."""

from typing import Any


class AppError(Exception):
    """Base class for expected application errors."""

    def __init__(
        self,
        code: int,
        message: str,
        status_code: int = 500,
        detail: Any = None,
    ) -> None:
        self.code = code
        self.message = message
        self.status_code = status_code
        self.detail = detail
        super().__init__(message)

    def to_dict(self) -> dict[str, Any]:
        return {"code": self.code, "message": self.message, "detail": self.detail}


class AuthError(AppError):
    """Authentication or authorization failure."""

    def __init__(
        self,
        message: str = "未授权或登录已失效",
        *,
        code: int = 4010,
        status_code: int = 401,
        detail: Any = None,
    ) -> None:
        super().__init__(code, message, status_code, detail)


class NotFoundError(AppError):
    """Requested resource does not exist for the current store."""

    def __init__(
        self,
        message: str = "资源不存在",
        *,
        code: int = 4040,
        status_code: int = 404,
        detail: Any = None,
    ) -> None:
        super().__init__(code, message, status_code, detail)


class ValidationAppError(AppError):
    """Business validation failure."""

    def __init__(
        self,
        message: str = "请求参数校验失败",
        *,
        code: int = 4220,
        status_code: int = 422,
        detail: Any = None,
    ) -> None:
        super().__init__(code, message, status_code, detail)