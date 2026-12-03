"""FastAPI application entry point."""

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.v1 import api_router
from app.core.config import settings
from app.core.exceptions import AppError
from app.core.security import install_log_redaction

logger = logging.getLogger(__name__)


def _error_response(
    code: int,
    message: str,
    detail: Any = None,
    status_code: int = 500,
) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"code": code, "message": message, "detail": detail},
    )


async def app_error_handler(_request: Request, exc: AppError) -> JSONResponse:
    return _error_response(exc.code, exc.message, exc.detail, exc.status_code)


async def validation_error_handler(
    _request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    return _error_response(
        4220,
        "请求参数校验失败",
        jsonable_encoder(exc.errors()),
        422,
    )


async def http_exception_handler(
    _request: Request,
    exc: StarletteHTTPException,
) -> JSONResponse:
    return _error_response(exc.status_code * 10, str(exc.detail), None, exc.status_code)


async def unhandled_exception_handler(_request: Request, exc: Exception) -> JSONResponse:
    logger.error("Unhandled application error: %s", exc.__class__.__name__)
    return _error_response(5000, "服务器内部错误", None, 500)


def create_app() -> FastAPI:
    """Build the FastAPI application with CORS, routers and error handlers."""
    install_log_redaction()
    application = FastAPI(
        title="SellerPilot AI API",
        version="0.1.0",
        description="Amazon cross-border operations and FBA replenishment agent API.",
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    application.include_router(api_router)

    application.add_exception_handler(AppError, app_error_handler)
    application.add_exception_handler(RequestValidationError, validation_error_handler)
    application.add_exception_handler(StarletteHTTPException, http_exception_handler)
    application.add_exception_handler(Exception, unhandled_exception_handler)
    return application


app = create_app()