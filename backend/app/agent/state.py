"""LangGraph agent state and trusted runtime context helpers."""

from collections.abc import Callable
from typing import Annotated, TypedDict

from langchain_core.messages import BaseMessage
from langchain_core.runnables import RunnableConfig
from langgraph.graph.message import add_messages
from sqlalchemy.orm import Session

from app.core.database import SessionLocal


class AgentState(TypedDict):
    """Conversation state passed across LangGraph nodes."""

    messages: Annotated[list[BaseMessage], add_messages]


def get_runtime_context(config: RunnableConfig) -> tuple[int, Callable[[], Session]]:
    """Extract trusted ``store_id`` and session factory from LangGraph ``RunnableConfig``."""
    configurable = config.get("configurable") or {}
    store_id = configurable.get("store_id")
    if not isinstance(store_id, int) or store_id <= 0:
        raise ValueError("Missing valid store_id in LangGraph configurable runtime context")
    session_factory = configurable.get("db_session_factory") or SessionLocal
    return store_id, session_factory
