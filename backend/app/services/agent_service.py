"""Agent conversation persistence and SSE streaming bridge."""

from collections.abc import AsyncGenerator, Callable
import json
import logging
from typing import Any
import uuid

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.graph import build_agent_graph
from app.core.database import SessionLocal
from app.core.exceptions import NotFoundError
from app.models.agent import AgentConversation
from app.models.base import utc_now
from app.schemas.agent import (
    ChatMessageRead,
    ConversationDetail,
    ConversationRead,
    ToolCallSummary,
)

logger = logging.getLogger(__name__)


def _format_sse(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False, default=str)}\n\n"


def _extract_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for block in content:
            if isinstance(block, str):
                parts.append(block)
            elif isinstance(block, dict) and block.get("type") == "text":
                parts.append(str(block.get("text", "")))
        return "".join(parts)
    return ""


def _summarize_tool_output(raw_output: Any) -> str:
    text = str(getattr(raw_output, "content", raw_output))
    try:
        parsed = json.loads(text)
    except Exception:
        return "工具执行完成"

    if isinstance(parsed, dict):
        if "items" in parsed and isinstance(parsed["items"], list):
            return f"返回 {len(parsed['items'])} 条记录"
        if "plans" in parsed and isinstance(parsed["plans"], list):
            return f"生成 {len(parsed['plans'])} 条补货测算"
        if "total_sales" in parsed:
            return f"总销售额 {parsed.get('total_sales')} {parsed.get('currency', '')}".strip()
        if "total_skus" in parsed:
            return f"共 {parsed.get('total_skus')} 个 SKU（高风险 {parsed.get('high_risk_count', 0)}）"
        if "replenishment" in parsed:
            rep = parsed["replenishment"]
            return f"汇总 {rep.get('total_skus_needing_restock', 0)} 个待补货 SKU"
    return "工具执行完成"


def list_conversations(db: Session, store_id: int, *, limit: int = 20) -> list[ConversationRead]:
    """List recent AI conversations scoped to ``store_id``."""
    rows = db.scalars(
        select(AgentConversation)
        .where(AgentConversation.store_id == store_id)
        .order_by(AgentConversation.last_active_at.desc(), AgentConversation.id.desc())
        .limit(limit)
    ).all()
    return [
        ConversationRead(
            conversation_uuid=r.conversation_uuid,
            title=r.title,
            last_active_at=r.last_active_at,
            created_at=r.created_at,
        )
        for r in rows
    ]


def get_conversation_detail(
    db: Session,
    store_id: int,
    conversation_uuid: str,
) -> ConversationDetail:
    """Fetch a single conversation and its persisted messages strictly within ``store_id``."""
    conv = db.scalar(
        select(AgentConversation).where(
            AgentConversation.store_id == store_id,
            AgentConversation.conversation_uuid == conversation_uuid,
        )
    )
    if conv is None:
        raise NotFoundError("对话会话不存在")

    messages = [ChatMessageRead.model_validate(m) for m in (conv.messages_json or [])]
    return ConversationDetail(
        conversation_uuid=conv.conversation_uuid,
        title=conv.title,
        last_active_at=conv.last_active_at,
        messages=messages,
    )


def _get_or_create_conversation(
    db: Session,
    store_id: int,
    conversation_id: str | None,
    first_message: str,
) -> AgentConversation:
    if conversation_id:
        existing = db.scalar(
            select(AgentConversation).where(
                AgentConversation.store_id == store_id,
                AgentConversation.conversation_uuid == conversation_id,
            )
        )
        if existing is None:
            raise NotFoundError("指定的对话会话不存在")
        return existing

    now = utc_now()
    title = first_message.strip().replace("\n", " ")[:40] or "新对话"
    conv = AgentConversation(
        store_id=store_id,
        conversation_uuid=str(uuid.uuid4()),
        title=title,
        messages_json=[],
        last_active_at=now,
    )
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return conv


async def stream_agent_chat(
    *,
    store_id: int,
    message: str,
    conversation_id: str | None = None,
    db_session_factory: Callable[[], Session] = SessionLocal,
    llm: BaseChatModel | None = None,
) -> AsyncGenerator[str, None]:
    """Stream LangGraph agent execution over SSE and persist messages to MySQL."""
    db = db_session_factory()
    try:
        conv = _get_or_create_conversation(db, store_id, conversation_id, message)
        conv_uuid = conv.conversation_uuid
        existing_messages = list(conv.messages_json or [])
    except NotFoundError as exc:
        db.close()
        yield _format_sse("error", {"message": exc.message})
        return
    except Exception as exc:
        logger.error("Failed to initialize agent conversation: %s", exc.__class__.__name__)
        db.close()
        yield _format_sse("error", {"message": "初始化会话失败，请稍后重试"})
        return
    finally:
        db.close()

    yield _format_sse("meta", {"conversation_id": conv_uuid})

    # Reconstruct recent 10 turns (20 messages) for multi-turn context.
    lc_history: list[BaseMessage] = []
    for item in existing_messages[-20:]:
        role = item.get("role")
        content = str(item.get("content", ""))
        if role == "user":
            lc_history.append(HumanMessage(content=content))
        elif role == "assistant":
            lc_history.append(AIMessage(content=content))
    lc_history.append(HumanMessage(content=message))

    graph = build_agent_graph(llm=llm)
    config = {
        "configurable": {
            "store_id": store_id,
            "db_session_factory": db_session_factory,
        }
    }

    assistant_tokens: list[str] = []
    tool_records: list[ToolCallSummary] = []
    active_tools: dict[str, dict[str, Any]] = {}
    fallback_final_text = ""

    try:
        async for event in graph.astream_events({"messages": lc_history}, config=config, version="v2"):
            kind = event.get("event")
            run_id = str(event.get("run_id", ""))
            name = str(event.get("name", ""))
            data = event.get("data") or {}

            if kind == "on_tool_start":
                raw_input = data.get("input")
                tool_input = raw_input if isinstance(raw_input, dict) else {"raw": str(raw_input)}
                # Never expose internal config keys if present
                clean_input = {k: v for k, v in tool_input.items() if k not in {"config", "store_id"}}
                active_tools[run_id] = {"tool": name, "input": clean_input}
                yield _format_sse(
                    "tool_start",
                    {"run_id": run_id, "tool": name, "input": clean_input},
                )
            elif kind == "on_tool_end":
                output = data.get("output")
                summary = _summarize_tool_output(output)
                meta = active_tools.pop(run_id, {"tool": name, "input": None})
                tool_records.append(
                    ToolCallSummary(
                        tool=meta["tool"],
                        status="success",
                        input=meta.get("input"),
                        summary=summary,
                    )
                )
                yield _format_sse(
                    "tool_end",
                    {
                        "run_id": run_id,
                        "tool": meta["tool"],
                        "status": "success",
                        "summary": summary,
                    },
                )
            elif kind == "on_chat_model_stream":
                chunk = data.get("chunk")
                if chunk is None:
                    continue
                if getattr(chunk, "tool_call_chunks", None):
                    continue
                text = _extract_text(getattr(chunk, "content", ""))
                if text:
                    assistant_tokens.append(text)
                    yield _format_sse("token", {"content": text})
            elif kind == "on_chat_model_end":
                output_msg = data.get("output")
                if output_msg is not None and not getattr(output_msg, "tool_calls", None):
                    text = _extract_text(getattr(output_msg, "content", ""))
                    if text:
                        fallback_final_text = text

        if not assistant_tokens and fallback_final_text:
            assistant_tokens.append(fallback_final_text)
            yield _format_sse("token", {"content": fallback_final_text})

        final_reply = "".join(assistant_tokens).strip()
        if not final_reply:
            final_reply = "已完成分析，但模型未返回有效文本内容。"

        now = utc_now()
        user_entry = {
            "role": "user",
            "content": message,
            "tool_calls": [],
            "created_at": now.isoformat(),
        }
        assistant_entry = {
            "role": "assistant",
            "content": final_reply,
            "tool_calls": [tc.model_dump(mode="json") for tc in tool_records],
            "created_at": now.isoformat(),
        }

        save_db = db_session_factory()
        try:
            conv_row = save_db.scalar(
                select(AgentConversation).where(
                    AgentConversation.store_id == store_id,
                    AgentConversation.conversation_uuid == conv_uuid,
                )
            )
            if conv_row is not None:
                conv_row.messages_json = [*list(conv_row.messages_json or []), user_entry, assistant_entry]
                conv_row.last_active_at = now
                save_db.commit()
        finally:
            save_db.close()

        yield _format_sse("done", {"conversation_id": conv_uuid})
    except Exception as exc:
        logger.error("Agent streaming failed: %s", exc.__class__.__name__)
        yield _format_sse("error", {"message": "AI 助手服务暂时不可用，请检查模型配置后重试"})
