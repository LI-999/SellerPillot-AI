"""End-to-end backend API & SSE streaming integration test."""

from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from sqlalchemy.orm import sessionmaker

from app.api.v1.agent import get_agent_llm, get_agent_session_factory
from app.api.v1.sync import get_sync_dispatcher
from app.core.config import settings
from app.main import app
from app.services.sync_service import execute_sync_job


class _FakeStreamingAgentModel(BaseChatModel):
    """Fake model invoking ``get_low_stock_products`` then returning a Chinese summary."""

    step: int = 0

    @property
    def _llm_type(self) -> str:
        return "fake-sse-model"

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: Any = None,
        **kwargs: Any,
    ) -> ChatResult:
        self.step += 1
        if self.step == 1:
            return ChatResult(
                generations=[
                    ChatGeneration(
                        message=AIMessage(
                            content="",
                            tool_calls=[
                                {
                                    "id": "call_low_stock",
                                    "name": "get_low_stock_products",
                                    "args": {"risk_level": "HIGH", "limit": 10},
                                }
                            ],
                        )
                    )
                ]
            )
        return ChatResult(
            generations=[
                ChatGeneration(
                    message=AIMessage(content="当前共有 4 个高风险低库存商品，建议优先安排补货。")
                )
            ]
        )


def _parse_sse_frames(raw_text: str) -> list[tuple[str, str]]:
    frames: list[tuple[str, str]] = []
    for block in raw_text.strip().split("\n\n"):
        event_name = ""
        data_line = ""
        for line in block.splitlines():
            if line.startswith("event:"):
                event_name = line[len("event:") :].strip()
            elif line.startswith("data:"):
                data_line = line[len("data:") :].strip()
        if event_name:
            frames.append((event_name, data_line))
    return frames


def test_full_mvp_api_and_sse_flow(client, db_session) -> None:
    # 1. Health & login
    assert client.get("/api/v1/health").status_code == 200
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"username": settings.DEMO_USERNAME, "password": settings.DEMO_PASSWORD},
    )
    assert login_resp.status_code == 200
    token = login_resp.json()["data"]["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 2. Trigger Mock sync synchronously via overridden dispatcher bound to test session
    def _sync_dispatch(job_id: int) -> str:
        execute_sync_job(db_session, job_id)
        return f"sync-test-{job_id}"

    app.dependency_overrides[get_sync_dispatcher] = lambda: _sync_dispatch
    try:
        trig = client.post("/api/v1/sync/trigger", headers=headers, json={"job_type": "FULL"})
        assert trig.status_code == 200
    finally:
        app.dependency_overrides.pop(get_sync_dispatcher, None)

    # 3. Analytics, Products, Inventory
    ov = client.get("/api/v1/analytics/overview?days=30", headers=headers)
    assert ov.status_code == 200
    ov_data = ov.json()["data"]
    assert float(ov_data["total_sales"]) > 0
    assert ov_data["active_products_count"] == 18
    assert ov_data["low_stock_count"] == 9  # 4 HIGH + 5 MEDIUM

    trend = client.get("/api/v1/analytics/trend?days=7", headers=headers)
    assert trend.status_code == 200
    assert len(trend.json()["data"]["points"]) == 7

    top = client.get("/api/v1/analytics/top-skus?days=30&limit=10", headers=headers)
    assert top.status_code == 200
    assert len(top.json()["data"]["items"]) == 10

    prods = client.get("/api/v1/products?page=1&page_size=20", headers=headers)
    assert prods.status_code == 200
    assert prods.json()["data"]["total"] == 18

    inv = client.get("/api/v1/inventory?risk_level=HIGH", headers=headers)
    assert inv.status_code == 200
    assert inv.json()["data"]["total"] == 4

    # 4. Replenishment calculate -> list -> confirm
    calc = client.post(
        "/api/v1/replenishment/calculate",
        headers=headers,
        json={"lead_time_days": 15, "safety_stock_days": 7},
    )
    assert calc.status_code == 200
    assert calc.json()["data"]["generated_count"] == 14

    plans = client.get("/api/v1/replenishment/plans", headers=headers)
    assert plans.status_code == 200
    first_plan_id = plans.json()["data"]["items"][0]["id"]

    patch_resp = client.patch(
        f"/api/v1/replenishment/plans/{first_plan_id}/status",
        headers=headers,
        json={"status": "CONFIRMED"},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["data"]["status"] == "CONFIRMED"

    # 5. Agent SSE chat + conversation persistence
    session_factory = sessionmaker(bind=db_session.get_bind(), autoflush=False, autocommit=False)
    app.dependency_overrides[get_agent_session_factory] = lambda: session_factory
    app.dependency_overrides[get_agent_llm] = lambda: _FakeStreamingAgentModel()
    try:
        with client.stream(
            "POST",
            "/api/v1/agent/chat",
            headers=headers,
            json={"message": "哪些 SKU 库存不足？"},
        ) as sse_resp:
            assert sse_resp.status_code == 200
            assert "text/event-stream" in sse_resp.headers["content-type"]
            raw_sse = "".join(sse_resp.iter_text())
    finally:
        app.dependency_overrides.pop(get_agent_session_factory, None)
        app.dependency_overrides.pop(get_agent_llm, None)

    frames = _parse_sse_frames(raw_sse)
    events = [ev for ev, _ in frames]
    assert events[0] == "meta"
    assert "tool_start" in events
    assert "tool_end" in events
    assert "token" in events
    assert events[-1] == "done"

    convs = client.get("/api/v1/agent/conversations", headers=headers)
    assert convs.status_code == 200
    conv_uuid = convs.json()["data"][0]["conversation_uuid"]

    detail = client.get(f"/api/v1/agent/conversations/{conv_uuid}", headers=headers)
    assert detail.status_code == 200
    msgs = detail.json()["data"]["messages"]
    assert len(msgs) == 2
    assert msgs[0]["role"] == "user"
    assert msgs[1]["role"] == "assistant"
    assert msgs[1]["tool_calls"][0]["tool"] == "get_low_stock_products"
