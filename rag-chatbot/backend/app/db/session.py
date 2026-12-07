"""SQLAlchemy engine, session factory, and PostgreSQL Row-Level Security (RLS) helpers."""

from collections.abc import Generator
from uuid import UUID

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings

# Non-superuser role created by migration; dropping into it per-transaction via
# `SET LOCAL ROLE` guarantees PostgreSQL enforces RLS policies even when the pool
# connects as the migration/owner user.
APP_RLS_ROLE = "rag_app"

engine = create_engine(
    settings.database_url,
    echo=settings.db_echo,
    pool_pre_ping=True,
    future=True,
)

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
    expire_on_commit=False,
    class_=Session,
)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a scoped SQLAlchemy session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def set_rls_context(
    db: Session,
    *,
    role: str,
    company_id: UUID | str | None = None,
    user_id: UUID | str | None = None,
    enforce_app_role: bool = True,
) -> None:
    """Apply transaction-local PostgreSQL RLS context variables.

    Uses `SET LOCAL ROLE rag_app` (automatically reverted on COMMIT/ROLLBACK) plus
    transaction-local `set_config(..., is_local=true)` variables consumed by the
    table RLS policies.
    """
    if enforce_app_role:
        db.execute(text(f"SET LOCAL ROLE {APP_RLS_ROLE}"))

    db.execute(
        text(
            "SELECT "
            "set_config('app.current_role', :role, true), "
            "set_config('app.current_company_id', :company_id, true), "
            "set_config('app.current_user_id', :user_id, true)"
        ),
        {
            "role": role,
            "company_id": str(company_id) if company_id is not None else "",
            "user_id": str(user_id) if user_id is not None else "",
        },
    )
