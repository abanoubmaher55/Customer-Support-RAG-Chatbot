"""Database package: SQLAlchemy base, engine/session management, RLS helpers, and ORM models."""

from app.db.base import Base
from app.db.models import (
    Company,
    Conversation,
    DocumentRecord,
    Message,
    QuestionLog,
    RefreshToken,
    User,
    UserRole,
)
from app.db.session import (
    APP_RLS_ROLE,
    SessionLocal,
    engine,
    get_db,
    set_rls_context,
)

__all__ = [
    "APP_RLS_ROLE",
    "Base",
    "Company",
    "Conversation",
    "DocumentRecord",
    "Message",
    "QuestionLog",
    "RefreshToken",
    "SessionLocal",
    "User",
    "UserRole",
    "engine",
    "get_db",
    "set_rls_context",
]
