"""Assistant conversations: persistence, history, LLM usage accounting."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.graph import AssistantGraph
from app.agents.llm import LLMMessage, get_llm_client
from app.agents.tools import TOOLS, ToolContext
from app.core.config import get_settings
from app.core.errors import NotFoundError, ValidationAppError
from app.models import ChatMessage, ChatSession, LlmUsage, User

HISTORY_MESSAGES = 8


def assistant_status() -> dict[str, Any]:
    settings = get_settings()
    configured = bool(settings.gemini_api_key)
    return {"llm_configured": configured, "model": settings.gemini_model if configured else None,
            "mode": "llm" if configured else "offline", "tools": sorted(TOOLS)}


def _session(db: Session, user: User, session_id: uuid.UUID) -> ChatSession:
    session = db.scalar(select(ChatSession).where(ChatSession.id == session_id, ChatSession.user_id == user.id))
    if session is None:
        raise NotFoundError("Conversation not found")
    return session


def list_sessions(db: Session, user: User) -> list[dict[str, Any]]:
    rows = db.scalars(select(ChatSession).where(ChatSession.user_id == user.id)
                      .order_by(ChatSession.updated_at.desc()).limit(30)).all()
    return [{"id": s.id, "title": s.title, "updated_at": s.updated_at} for s in rows]


def create_session(db: Session, user: User) -> ChatSession:
    session = ChatSession(user_id=user.id, title="New conversation", state={})
    db.add(session)
    db.flush()
    return session


def messages(db: Session, user: User, session_id: uuid.UUID) -> list[ChatMessage]:
    _session(db, user, session_id)
    return list(db.scalars(select(ChatMessage).where(ChatMessage.session_id == session_id)
                           .order_by(ChatMessage.created_at)).all())


def delete_session(db: Session, user: User, session_id: uuid.UUID) -> None:
    db.delete(_session(db, user, session_id))


def send_message(db: Session, user: User, session_id: uuid.UUID, text: str) -> ChatMessage:
    text = text.strip()
    if not text:
        raise ValidationAppError("Message is empty")
    if len(text) > 1000:
        raise ValidationAppError("Message is too long (1,000 characters max)")
    session = _session(db, user, session_id)
    prior = messages(db, user, session_id)[-HISTORY_MESSAGES:]
    history = [LLMMessage("user" if m.role == "user" else "model", m.content) for m in prior]
    db.add(ChatMessage(session_id=session.id, user_id=user.id, role="user", content=text))
    if session.title == "New conversation":
        session.title = text[:80]
    state = dict(session.state or {})
    graph = AssistantGraph(ToolContext(db, user, state), get_llm_client())
    outcome = graph.run(text, history)
    session.state = state
    for turn in outcome.usage:
        db.add(LlmUsage(user_id=user.id, model=graph.llm.model if graph.llm else "none",
                        input_tokens=turn.input_tokens, output_tokens=turn.output_tokens, latency_ms=turn.latency_ms))
    cards = [card for r in outcome.results for card in r.cards]
    tool_calls = [{"name": r.name, "ok": r.ok, "summary": r.summary} for r in outcome.results]
    content = outcome.text
    if outcome.notices:
        content = " ".join(outcome.notices) + "\n\n" + content
    reply = ChatMessage(session_id=session.id, user_id=user.id, role="assistant", content=content, mode=outcome.mode,
                        tool_calls=tool_calls + ([{"name": "grounding_validator", "ok": False,
                                                    "summary": "LLM text replaced by verified tool summary"}]
                                                   if outcome.validator_replaced else []),
                        cards=cards)
    db.add(reply)
    db.flush()
    return reply
