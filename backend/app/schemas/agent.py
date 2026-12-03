"""Schemas for AI operations assistant conversations and SSE chat requests."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class ToolCallSummary(BaseModel):
    """Compact record of a business tool execution during an assistant turn."""

    tool: str
    status: str
    input: dict[str, Any] | None = None
    summary: str | None = None


class ChatMessageRead(BaseModel):
    """Persisted conversation message."""

    role: Literal["user", "assistant"]
    content: str
    tool_calls: list[ToolCallSummary] = Field(default_factory=list)
    created_at: datetime


class ChatRequest(BaseModel):
    """Request payload for ``POST /api/v1/agent/chat``."""

    conversation_id: str | None = Field(default=None, max_length=64)
    message: str = Field(..., min_length=1, max_length=2000)


class ConversationRead(BaseModel):
    """Summary entry for conversation history list."""

    conversation_uuid: str
    title: str
    last_active_at: datetime
    created_at: datetime


class ConversationDetail(BaseModel):
    """Full conversation history including tool call records."""

    conversation_uuid: str
    title: str
    last_active_at: datetime
    messages: list[ChatMessageRead]
