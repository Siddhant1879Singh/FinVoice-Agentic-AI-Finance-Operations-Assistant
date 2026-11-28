"""AI Assistant chat, SSE streaming, conversation history, and voice session routes."""

import json
from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload
from sse_starlette.sse import EventSourceResponse

from app.agents.graph import run_finvoice_workflow
from app.core.errors import ResourceNotFoundError
from app.core.security import get_current_user
from app.database.models import Conversation, Message, User
from app.database.session import get_db

router = APIRouter(prefix="/api/assistant", tags=["AI Assistant"])


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    conversation_id: str | None = None
    mode: str = "text"
    prompt_version: str = "v1.0"
    stream: bool = False


class ChatResponse(BaseModel):
    conversation_id: str
    message_id: str
    detected_intent: str
    task_status: str
    final_response: str
    timeline: list[dict[str, Any]]
    citations: list[dict[str, Any]]
    financial_calculations: dict[str, Any]
    approval_request: dict[str, Any] | None = None
    tool_execution_logs: list[dict[str, Any]]


def _get_or_create_conversation(db: Session, user: User, conversation_id: str | None, first_msg: str, mode: str) -> Conversation:
    if conversation_id:
        conv = db.get(Conversation, conversation_id)
        if conv and conv.user_id == user.id:
            return conv
    conv = Conversation(
        user_id=user.id,
        title=first_msg[:80].strip() or "Finance Operation",
        mode=mode,
    )
    db.add(conv)
    db.flush()
    return conv


@router.post("/chat")
def chat_with_assistant(
    payload: ChatRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    conv = _get_or_create_conversation(db, current_user, payload.conversation_id, payload.message, payload.mode)
    user_msg = Message(conversation_id=conv.id, role="user", content=payload.message)
    db.add(user_msg)
    db.flush()

    state = run_finvoice_workflow(
        db,
        user_id=current_user.id,
        user_role=current_user.role,
        user_request=payload.message,
        conversation_id=conv.id,
        mode=payload.mode,
        prompt_version=payload.prompt_version,
    )

    assistant_msg = Message(
        conversation_id=conv.id,
        role="assistant",
        content=state.get("final_response", ""),
        metadata_json={
            "detected_intent": state.get("detected_intent"),
            "task_status": state.get("task_status"),
            "timeline": state.get("timeline", []),
            "citations": state.get("citations", []),
            "approval_request": state.get("approval_request"),
            "financial_calculations": state.get("financial_calculations", {}),
        },
    )
    db.add(assistant_msg)
    db.commit()
    db.refresh(assistant_msg)

    response_payload = ChatResponse(
        conversation_id=conv.id,
        message_id=assistant_msg.id,
        detected_intent=state.get("detected_intent", "general_query"),
        task_status=state.get("task_status", "completed"),
        final_response=state.get("final_response", ""),
        timeline=state.get("timeline", []),
        citations=state.get("citations", []),
        financial_calculations=state.get("financial_calculations", {}),
        approval_request=state.get("approval_request"),
        tool_execution_logs=state.get("tool_execution_logs", []),
    )

    if payload.stream:
        async def _sse_gen():
            for step in response_payload.timeline:
                yield {"event": "timeline", "data": json.dumps(step)}
            yield {"event": "result", "data": response_payload.model_dump_json()}
            yield {"event": "done", "data": "{}"}

        return EventSourceResponse(_sse_gen())

    return response_payload


@router.get("/conversations")
def list_conversations(
    limit: int = Query(default=25, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    rows = db.scalars(
        select(Conversation)
        .where(Conversation.user_id == current_user.id)
        .order_by(Conversation.updated_at.desc())
        .limit(limit)
    ).all()
    return [
        {
            "id": c.id,
            "title": c.title,
            "mode": c.mode,
            "created_at": c.created_at,
            "updated_at": c.updated_at,
        }
        for c in rows
    ]


@router.get("/conversations/{conversation_id}")
def get_conversation_detail(
    conversation_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    conv = (
        db.execute(
            select(Conversation)
            .where(Conversation.id == conversation_id, Conversation.user_id == current_user.id)
            .options(joinedload(Conversation.messages))
        )
        .unique()
        .scalar_one_or_none()
    )
    if not conv:
        raise ResourceNotFoundError("Conversation", conversation_id)
    return {
        "id": conv.id,
        "title": conv.title,
        "mode": conv.mode,
        "created_at": conv.created_at,
        "messages": [
            {
                "id": m.id,
                "role": m.role,
                "content": m.content,
                "metadata": m.metadata_json,
                "created_at": m.created_at,
            }
            for m in conv.messages
        ],
    }
