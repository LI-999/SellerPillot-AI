"""Version 1 REST API router."""

from fastapi import APIRouter

from app.api.v1.agent import router as agent_router
from app.api.v1.analytics import router as analytics_router
from app.api.v1.auth import router as auth_router
from app.api.v1.health import router as health_router
from app.api.v1.inventory import router as inventory_router
from app.api.v1.products import router as products_router
from app.api.v1.replenishment import router as replenishment_router
from app.api.v1.stores import router as stores_router
from app.api.v1.sync import router as sync_router

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(health_router)
api_router.include_router(auth_router)
api_router.include_router(stores_router)
api_router.include_router(sync_router)
api_router.include_router(analytics_router)
api_router.include_router(products_router)
api_router.include_router(inventory_router)
api_router.include_router(replenishment_router)
api_router.include_router(agent_router)

__all__ = ["api_router"]
