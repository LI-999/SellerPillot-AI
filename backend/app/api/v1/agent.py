"""AI operations assistant endpoints (SSE chat stream and conversation history)."""

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.database import SessionLocal, get_db
from app.core.deps import AuthContext, get_current_context
from app.schemas.agent import ChatRequest, ConversationDetail, ConversationRead
from app.schemas.common import ApiResponse
from app.services.agent_service import (
    get_conversation_detail,
    list_conversations,
    stream_agent_chat,
)

router = APIRouter(prefix="/agent", tags=["agent"])


def get_agent_session_factory():
    """Dependency returning SQLAlchemy session factory (overridable in tests)."""
    return SessionLocal


def get_agent_llm():
    """Dependency returning optional LLM override (``None`` uses default settings)."""
    return None


@router.post("/chat", summary="Stream AI operations assistant response via SSE")
async def chat_with_agent(
    payload: ChatRequest,
    ctx: AuthContext = Depends(get_current_context),
    session_factory=Depends(get_agent_session_factory),
    llm=Depends(get_agent_llm),
) -> StreamingResponse:
    """Stream tool execution status and markdown tokens over Server-Sent Events."""
    generator = stream_agent_chat(
        store_id=ctx.store_id,
        message=payload.message,
        conversation_id=payload.conversation_id,
        db_session_factory=session_factory,
        llm=llm,
    )
    return StreamingResponse(
        generator,
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get(
    "/conversations",
    response_model=ApiResponse[list[ConversationRead]],
    summary="List AI conversations",
)
def read_conversations(
    limit: int = Query(default=20, ge=1, le=50),
    ctx: AuthContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> ApiResponse[list[ConversationRead]]:
    """List recent conversation summaries for the active store."""
    return ApiResponse(data=list_conversations(db, ctx.store_id, limit=limit))


@router.get(
    "/conversations/{conversation_uuid}",
    response_model=ApiResponse[ConversationDetail],
    summary="Get AI conversation history",
)
def read_conversation_detail(
    conversation_uuid: str,
    ctx: AuthContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> ApiResponse[ConversationDetail]:
    """Return full message and tool call history for a conversation."""
    return ApiResponse(data=get_conversation_detail(db, ctx.store_id, conversation_uuid))
