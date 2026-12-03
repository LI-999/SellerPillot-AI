"""Tests for LangGraph 6 business tools, schema security, and tool-calling graph loop."""

import asyncio
from datetime import datetime, timezone
import json
from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from sqlalchemy.orm import sessionmaker

from app.adapters.mock_provider import MockAmazonAdapter
from app.agent.graph import build_agent_graph
from app.agent.tools import (
    TOOLS,
    calculate_replenishment,
    generate_replenishment_report,
    get_inventory_summary,
    get_low_stock_products,
    get_sales_summary,
    get_top_selling_skus,
)
from app.models.store import AmazonStore
from app.services.sync_service import create_sync_job, execute_sync_job


class _FakeToolCallingChatModel(BaseChatModel):
    """Deterministic fake chat model that triggers one tool call then summarizes."""

    calls: int = 0

    @property
    def _llm_type(self) -> str:
        return "fake-tool-calling"

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: Any = None,
        **kwargs: Any,
    ) -> ChatResult:
        self.calls += 1
        if self.calls == 1:
            ai_msg = AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "call_1",
                        "name": "get_sales_summary",
                        "args": {"days": 30},
                    }
                ],
            )
        else:
            ai_msg = AIMessage(content="根据系统统计，最近 30 天店铺销售汇总已查询完成。")
        return ChatResult(generations=[ChatGeneration(message=ai_msg)])


def _seed_store(db_session) -> AmazonStore:
    ref = datetime(2026, 12, 3, 12, 0, tzinfo=timezone.utc)
    store = AmazonStore(
        store_name="Agent Test Store",
        seller_id="S-AGT",
        marketplace_id="ATVPDKIKX0DER",
        region="NA",
    )
    db_session.add(store)
    db_session.commit()
    db_session.refresh(store)

    job = create_sync_job(db_session, store.id, "FULL")
    execute_sync_job(db_session, job.id, adapter=MockAmazonAdapter(reference_now=ref))
    return store


def test_agent_tools_forbid_store_id_in_schema() -> None:
    assert len(TOOLS) == 6
    for t in TOOLS:
        schema = t.args_schema.model_json_schema()
        props = schema.get("properties", {})
        assert "store_id" not in props, f"store_id leaked into schema of {t.name}"


def test_all_six_agent_tools_and_isolation(db_session) -> None:
    store = _seed_store(db_session)
    other_store = AmazonStore(store_name="Empty Store", seller_id="S-EMPTY", marketplace_id="US", region="NA")
    db_session.add(other_store)
    db_session.commit()
    db_session.refresh(other_store)

    session_factory = sessionmaker(bind=db_session.get_bind(), autoflush=False, autocommit=False)
    cfg = {"configurable": {"store_id": store.id, "db_session_factory": session_factory}}
    other_cfg = {"configurable": {"store_id": other_store.id, "db_session_factory": session_factory}}

    sales = json.loads(get_sales_summary.invoke({"days": 30}, config=cfg))
    assert float(sales["total_sales"]) > 0
    assert sales["sync_mode"] == "mock"

    # Store isolation via RunnableConfig
    empty_sales = json.loads(get_sales_summary.invoke({"days": 30}, config=other_cfg))
    assert empty_sales["total_orders"] == 0

    top = json.loads(get_top_selling_skus.invoke({"days": 30, "limit": 5}, config=cfg))
    assert len(top["items"]) == 5

    inv_summary = json.loads(get_inventory_summary.invoke({}, config=cfg))
    assert inv_summary["total_skus"] == 18
    assert inv_summary["insufficient_data_count"] == 2

    low_stock = json.loads(get_low_stock_products.invoke({"risk_level": "HIGH", "limit": 10}, config=cfg))
    assert len(low_stock["items"]) == 4

    rep = json.loads(
        calculate_replenishment.invoke(
            {"sku": "SP-USBC-HUB-01", "lead_time_days": 15, "safety_stock_days": 7},
            config=cfg,
        )
    )
    assert rep["generated_count"] == 1
    assert rep["plans"][0]["sku"] == "SP-USBC-HUB-01"

    report = json.loads(generate_replenishment_report.invoke({"days": 30}, config=cfg))
    assert report["store"]["sync_mode"] == "mock"
    assert len(report["high_risk_skus"]) == 4
    assert len(report["insufficient_data_skus"]) == 2
    assert report["replenishment"]["total_skus_needing_restock"] > 0


def test_langgraph_agent_loop_with_fake_llm(db_session) -> None:
    store = _seed_store(db_session)
    session_factory = sessionmaker(bind=db_session.get_bind(), autoflush=False, autocommit=False)
    graph = build_agent_graph(llm=_FakeToolCallingChatModel())

    result = asyncio.run(
        graph.ainvoke(
            {"messages": [("user", "最近30天销售额是多少？")]},
            config={"configurable": {"store_id": store.id, "db_session_factory": session_factory}},
        )
    )
    assert len(result["messages"]) >= 3
    assert "最近 30 天" in result["messages"][-1].content
