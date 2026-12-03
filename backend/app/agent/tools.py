"""LangGraph business tools calling Service layer with trusted ``store_id`` injection."""

import json
from typing import Any, Literal

from langchain_core.runnables import RunnableConfig
from langchain_core.tools import tool
from pydantic import BaseModel, Field

from app.agent.state import get_runtime_context
from app.schemas.inventory import RiskLevel
from app.services.analytics_service import (
    get_sales_overview,
    get_top_selling_skus as svc_get_top_skus,
)
from app.services.inventory_service import (
    get_inventory_summary as svc_get_inventory_summary,
    list_inventory,
)
from app.services.replenishment_service import calculate_and_save_plans
from app.services.store_service import get_current_store_read


def _serialize(payload: Any) -> str:
    return json.dumps(payload, ensure_ascii=False, default=str)


class GetSalesSummaryInput(BaseModel):
    """Input schema for ``get_sales_summary`` (no ``store_id`` permitted)."""

    days: int = Field(default=30, ge=1, le=365, description="统计最近天数，如 7 或 30")


class GetTopSellingSkusInput(BaseModel):
    """Input schema for ``get_top_selling_skus``."""

    days: int = Field(default=30, ge=1, le=365, description="统计最近天数")
    limit: int = Field(default=10, ge=1, le=20, description="返回销量排行前 N 个商品")


class GetInventorySummaryInput(BaseModel):
    """Input schema for ``get_inventory_summary``."""

    keyword: str | None = Field(default=None, max_length=64, description="可选 SKU 或 ASIN 关键字")


class GetLowStockProductsInput(BaseModel):
    """Input schema for ``get_low_stock_products``."""

    risk_level: Literal["HIGH", "MEDIUM", "ALL"] = Field(
        default="ALL",
        description="筛选风险等级：HIGH(高风险)、MEDIUM(中风险) 或 ALL(高+中风险)",
    )
    limit: int = Field(default=20, ge=1, le=50, description="最多返回商品条数")


class CalculateReplenishmentInput(BaseModel):
    """Input schema for ``calculate_replenishment``."""

    sku: str | None = Field(default=None, min_length=1, max_length=64, description="指定单个 SKU，留空则计算全店")
    lead_time_days: int | None = Field(default=None, ge=1, le=180, description="采购周期天数，留空使用店铺默认值")
    safety_stock_days: int | None = Field(default=None, ge=0, le=90, description="安全库存天数，留空使用店铺默认值")


class GenerateReplenishmentReportInput(BaseModel):
    """Input schema for ``generate_replenishment_report``."""

    days: int = Field(default=30, ge=1, le=365, description="销售统计天数")
    lead_time_days: int | None = Field(default=None, ge=1, le=180, description="采购周期天数")
    safety_stock_days: int | None = Field(default=None, ge=0, le=90, description="安全库存天数")


@tool("get_sales_summary", args_schema=GetSalesSummaryInput)
def get_sales_summary(days: int = 30, *, config: RunnableConfig) -> str:
    """查询当前店铺指定天数内的总销售额、总订单量、在售商品数、低库存预警数与数据模式。"""
    store_id, session_factory = get_runtime_context(config)
    db = session_factory()
    try:
        overview = get_sales_overview(db, store_id, days=days)
        return _serialize(overview.model_dump(mode="json"))
    finally:
        db.close()


@tool("get_top_selling_skus", args_schema=GetTopSellingSkusInput)
def get_top_selling_skus(days: int = 30, limit: int = 10, *, config: RunnableConfig) -> str:
    """查询当前店铺指定天数内有效销量排行 Top N 商品明细及销售额占比。"""
    store_id, session_factory = get_runtime_context(config)
    db = session_factory()
    try:
        top = svc_get_top_skus(db, store_id, days=days, limit=limit)
        return _serialize(top.model_dump(mode="json"))
    finally:
        db.close()


@tool("get_inventory_summary", args_schema=GetInventorySummaryInput)
def get_inventory_summary(keyword: str | None = None, *, config: RunnableConfig) -> str:
    """查询当前店铺 FBA 库存总体概览及各风险等级分布；如提供 keyword 则同时返回匹配商品明细。"""
    store_id, session_factory = get_runtime_context(config)
    db = session_factory()
    try:
        if keyword:
            inv = list_inventory(db, store_id, keyword=keyword, page=1, page_size=20)
            return _serialize(inv.model_dump(mode="json"))
        summary = svc_get_inventory_summary(db, store_id)
        return _serialize(summary.model_dump(mode="json"))
    finally:
        db.close()


@tool("get_low_stock_products", args_schema=GetLowStockProductsInput)
def get_low_stock_products(
    risk_level: Literal["HIGH", "MEDIUM", "ALL"] = "ALL",
    limit: int = 20,
    *,
    config: RunnableConfig,
) -> str:
    """查询当前店铺处于高风险或中风险断货预警状态的商品列表、可售天数与库存情况。"""
    store_id, session_factory = get_runtime_context(config)
    db = session_factory()
    try:
        if risk_level == "HIGH":
            res = list_inventory(db, store_id, risk_level=RiskLevel.HIGH, page=1, page_size=limit)
            items = [i.model_dump(mode="json") for i in res.items]
        elif risk_level == "MEDIUM":
            res = list_inventory(db, store_id, risk_level=RiskLevel.MEDIUM, page=1, page_size=limit)
            items = [i.model_dump(mode="json") for i in res.items]
        else:
            high_res = list_inventory(db, store_id, risk_level=RiskLevel.HIGH, page=1, page_size=limit)
            med_res = list_inventory(db, store_id, risk_level=RiskLevel.MEDIUM, page=1, page_size=limit)
            items = [i.model_dump(mode="json") for i in (high_res.items + med_res.items)[:limit]]
            res = high_res
        return _serialize({"summary": res.summary.model_dump(mode="json"), "items": items})
    finally:
        db.close()


@tool("calculate_replenishment", args_schema=CalculateReplenishmentInput)
def calculate_replenishment(
    sku: str | None = None,
    lead_time_days: int | None = None,
    safety_stock_days: int | None = None,
    *,
    config: RunnableConfig,
) -> str:
    """使用确定性补货算法计算指定 SKU 或全店商品的建议补货数量与完整计算依据。"""
    store_id, session_factory = get_runtime_context(config)
    db = session_factory()
    try:
        result = calculate_and_save_plans(
            db,
            store_id,
            sku=sku,
            lead_time_days=lead_time_days,
            safety_stock_days=safety_stock_days,
            persist=False,
        )
        return _serialize(result.model_dump(mode="json"))
    finally:
        db.close()


@tool("generate_replenishment_report", args_schema=GenerateReplenishmentReportInput)
def generate_replenishment_report(
    days: int = 30,
    lead_time_days: int | None = None,
    safety_stock_days: int | None = None,
    *,
    config: RunnableConfig,
) -> str:
    """汇总当前店铺销售概览、库存风险分布、缺货预警商品及确定性补货建议，用于生成综合运营分析报告。"""
    store_id, session_factory = get_runtime_context(config)
    db = session_factory()
    try:
        store = get_current_store_read(db, store_id)
        overview = get_sales_overview(db, store_id, days=days)
        high_risk = list_inventory(db, store_id, risk_level=RiskLevel.HIGH, page=1, page_size=20)
        med_risk = list_inventory(db, store_id, risk_level=RiskLevel.MEDIUM, page=1, page_size=20)
        insufficient = list_inventory(
            db, store_id, risk_level=RiskLevel.INSUFFICIENT_DATA, page=1, page_size=20
        )
        replenish = calculate_and_save_plans(
            db,
            store_id,
            lead_time_days=lead_time_days,
            safety_stock_days=safety_stock_days,
            persist=False,
        )
        need_restock = [p.model_dump(mode="json") for p in replenish.plans if p.recommended_qty > 0]
        payload = {
            "store": {
                "store_name": store.store_name,
                "sync_mode": store.sync_mode,
                "currency": store.currency,
            },
            "sales_overview": overview.model_dump(mode="json"),
            "inventory_summary": high_risk.summary.model_dump(mode="json"),
            "high_risk_skus": [i.model_dump(mode="json") for i in high_risk.items],
            "medium_risk_skus": [i.model_dump(mode="json") for i in med_risk.items],
            "insufficient_data_skus": [i.model_dump(mode="json") for i in insufficient.items],
            "replenishment": {
                "lead_time_days": replenish.lead_time_days,
                "safety_stock_days": replenish.safety_stock_days,
                "total_skus_needing_restock": len(need_restock),
                "total_recommended_units": sum(p["recommended_qty"] for p in need_restock),
                "plans": need_restock,
            },
        }
        return _serialize(payload)
    finally:
        db.close()


TOOLS = [
    get_sales_summary,
    get_top_selling_skus,
    get_inventory_summary,
    get_low_stock_products,
    calculate_replenishment,
    generate_replenishment_report,
]
