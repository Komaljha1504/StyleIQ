from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field

from app.core.deps import CurrentUser, DbSession, user_rate_limit
from app.models import ChatMessage
from app.services import assistant_service

router = APIRouter(prefix="/assistant", tags=["assistant"])
assistant_limit = Depends(user_rate_limit("assistant", "rate_limit_assistant_per_hour", 3600))


class MessageIn(BaseModel):
    content: str = Field(min_length=1, max_length=1000)


class MessageOut(BaseModel):
    id: uuid.UUID
    role: str
    content: str
    mode: str | None
    tool_calls: list[dict[str, Any]]
    cards: list[dict[str, Any]]
    created_at: datetime


def _out(m: ChatMessage) -> MessageOut:
    return MessageOut(
        id=m.id,
        role=m.role,
        content=m.content,
        mode=m.mode,
        tool_calls=list(m.tool_calls or []),
        cards=list(m.cards or []),
        created_at=m.created_at,
    )


@router.get("/status")
def status() -> dict[str, Any]:
    return assistant_service.assistant_status()


@router.get("/sessions")
def sessions(user: CurrentUser, db: DbSession) -> list[dict[str, Any]]:
    return assistant_service.list_sessions(db, user)


@router.post("/sessions", status_code=201)
def create(user: CurrentUser, db: DbSession) -> dict[str, Any]:
    s = assistant_service.create_session(db, user)
    return {"id": s.id, "title": s.title, "updated_at": s.updated_at}


@router.get("/sessions/{session_id}/messages", response_model=list[MessageOut])
def messages(user: CurrentUser, db: DbSession, session_id: uuid.UUID) -> list[MessageOut]:
    return [_out(m) for m in assistant_service.messages(db, user, session_id)]


@router.post("/sessions/{session_id}/messages", response_model=MessageOut, dependencies=[assistant_limit])
def send(user: CurrentUser, db: DbSession, session_id: uuid.UUID, body: MessageIn) -> MessageOut:
    return _out(assistant_service.send_message(db, user, session_id, body.content))


@router.delete("/sessions/{session_id}", status_code=204)
def delete(user: CurrentUser, db: DbSession, session_id: uuid.UUID) -> Response:
    assistant_service.delete_session(db, user, session_id)
    return Response(status_code=204)
