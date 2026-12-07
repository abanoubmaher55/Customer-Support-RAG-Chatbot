"""PostgreSQL-backed conversation and message persistence service."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import UUID

from sqlalchemy import case, exists, func, or_, select
from sqlalchemy.orm import Session

from app.db.models import Conversation, Message, MessageRole, User
from app.models.schemas import Source


def title_from_question(question: str) -> str:
    """Build a concise sidebar title from the first question in a conversation."""
    one_line = " ".join(question.split()).strip()
    if not one_line:
        return "New Chat"
    return f"{one_line[:47]}…" if len(one_line) > 48 else one_line


def list_user_conversations(
    db: Session,
    *,
    company_id: UUID,
    user_id: UUID,
    limit: int = 50,
) -> list[Conversation]:
    """Return a visitor's active conversations within one company, newest first."""
    return list(
        db.execute(
            select(Conversation)
            .where(
                Conversation.company_id == company_id,
                Conversation.user_id == user_id,
                Conversation.is_archived.is_(False),
            )
            .order_by(Conversation.updated_at.desc())
            .limit(limit)
        ).scalars()
    )


def get_user_conversation(
    db: Session,
    *,
    company_id: UUID,
    user_id: UUID,
    conversation_id: UUID,
) -> Conversation | None:
    """Fetch one conversation owned by the visitor in this company."""
    return db.execute(
        select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.company_id == company_id,
            Conversation.user_id == user_id,
        )
    ).scalar_one_or_none()


def get_conversation_messages(
    db: Session,
    *,
    company_id: UUID,
    conversation_id: UUID,
) -> list[Message]:
    """Fetch all messages in a conversation ordered chronologically."""
    role_order = case((Message.role == MessageRole.USER, 0), else_=1)
    return list(
        db.execute(
            select(Message)
            .where(
                Message.conversation_id == conversation_id,
                Message.company_id == company_id,
            )
            .order_by(Message.created_at.asc(), role_order.asc(), Message.id.asc())
        ).scalars()
    )


def get_recent_turns(
    db: Session,
    *,
    company_id: UUID,
    conversation_id: UUID,
    max_turns: int,
) -> list[tuple[str, str]]:
    """Return the last `max_turns` (user, assistant) pairs for RAG contextualization."""
    if max_turns <= 0:
        return []
    messages = get_conversation_messages(
        db,
        company_id=company_id,
        conversation_id=conversation_id,
    )
    turns: list[tuple[str, str]] = []
    pending_question: str | None = None
    for msg in messages:
        if msg.role == MessageRole.USER:
            pending_question = msg.content
        elif msg.role == MessageRole.ASSISTANT and pending_question is not None:
            turns.append((pending_question, msg.content))
            pending_question = None
    return turns[-max_turns:]


def create_conversation(
    db: Session,
    *,
    company_id: UUID,
    user_id: UUID,
    title: str,
) -> Conversation:
    """Create and persist a new conversation row."""
    conv = Conversation(
        company_id=company_id,
        user_id=user_id,
        title=title[:120],
    )
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return conv


def save_exchange(
    db: Session,
    *,
    company_id: UUID,
    conversation_id: UUID,
    question: str,
    answer: str,
    sources: list[Source],
    response_ms: float | None = None,
) -> tuple[Message, Message]:
    """Persist a user question and assistant answer; triggers update message_count & updated_at."""
    user_ts = datetime.now(timezone.utc)
    assistant_ts = user_ts + timedelta(milliseconds=1)

    user_msg = Message(
        conversation_id=conversation_id,
        company_id=company_id,
        role=MessageRole.USER,
        content=question,
        sources=[],
        created_at=user_ts,
    )
    db.add(user_msg)
    db.flush()

    assistant_msg = Message(
        conversation_id=conversation_id,
        company_id=company_id,
        role=MessageRole.ASSISTANT,
        content=answer,
        sources=[s.model_dump() for s in sources],
        response_ms=response_ms,
        created_at=assistant_ts,
    )
    db.add(assistant_msg)
    db.commit()
    db.refresh(user_msg)
    db.refresh(assistant_msg)
    return user_msg, assistant_msg


def delete_user_conversation(
    db: Session,
    *,
    company_id: UUID,
    user_id: UUID,
    conversation_id: UUID,
) -> bool:
    """Delete a conversation owned by the visitor; returns True if deleted."""
    conv = get_user_conversation(
        db,
        company_id=company_id,
        user_id=user_id,
        conversation_id=conversation_id,
    )
    if conv is None:
        return False
    db.delete(conv)
    db.commit()
    return True


def update_message_feedback(
    db: Session,
    *,
    company_id: UUID,
    user_id: UUID,
    message_id: UUID,
    feedback: str | None,
) -> Message | None:
    """Set or clear 'up'/'down' feedback on an assistant message owned by the visitor."""
    msg = db.execute(
        select(Message)
        .join(Conversation, Conversation.id == Message.conversation_id)
        .where(
            Message.id == message_id,
            Message.company_id == company_id,
            Message.role == MessageRole.ASSISTANT,
            Conversation.user_id == user_id,
        )
    ).scalar_one_or_none()
    if msg is None:
        return None
    msg.feedback = feedback
    db.commit()
    db.refresh(msg)
    return msg


# ------------------------------------------------------------------ Admin Conversation Browser


def list_company_conversations(
    db: Session,
    *,
    company_id: UUID,
    page: int = 1,
    limit: int = 20,
    search: str | None = None,
) -> tuple[list[tuple[Conversation, User]], int]:
    """Return paginated customer conversations belonging to one company for its admins."""
    filters = [Conversation.company_id == company_id]
    cleaned_search = (search or "").strip()
    if cleaned_search:
        pattern = f"%{cleaned_search}%"
        msg_match = exists(
            select(Message.id).where(
                Message.conversation_id == Conversation.id,
                Message.company_id == company_id,
                Message.content.ilike(pattern),
            )
        )
        filters.append(
            or_(
                Conversation.title.ilike(pattern),
                User.full_name.ilike(pattern),
                msg_match,
            )
        )

    total = int(
        db.execute(
            select(func.count(Conversation.id))
            .join(User, User.id == Conversation.user_id)
            .where(*filters)
        ).scalar_one()
    )

    offset = max(0, (page - 1) * limit)
    rows = db.execute(
        select(Conversation, User)
        .join(User, User.id == Conversation.user_id)
        .where(*filters)
        .order_by(Conversation.updated_at.desc())
        .offset(offset)
        .limit(limit)
    ).all()
    return [(conv, user) for conv, user in rows], total


def get_company_conversation(
    db: Session,
    *,
    company_id: UUID,
    conversation_id: UUID,
) -> tuple[Conversation, User, list[Message]] | None:
    """Return one conversation, its visitor, and all chronological messages for a company admin."""
    row = db.execute(
        select(Conversation, User)
        .join(User, User.id == Conversation.user_id)
        .where(
            Conversation.id == conversation_id,
            Conversation.company_id == company_id,
        )
    ).one_or_none()
    if row is None:
        return None
    conv, user = row
    messages = get_conversation_messages(
        db,
        company_id=company_id,
        conversation_id=conv.id,
    )
    return conv, user, messages
