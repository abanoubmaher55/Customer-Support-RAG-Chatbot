"""Company-scoped customer question log backed by PostgreSQL (`question_logs`).

Every question sent to POST /c/{slug}/chat is recorded here with its company_id,
conversation_id, user_id, message_id, cited sources, and latency. Embeddings for
topic clustering are filled in lazily so a failing embedding call never loses a
question.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import UUID

import numpy as np
from sqlalchemy import delete, insert, select, update

from app.db.models import QuestionLog, UserRole
from app.db.session import SessionLocal, set_rls_context
from app.ml import embeddings as ml_embeddings

logger = logging.getLogger(__name__)

EMBED_BATCH_SIZE = 100


@dataclass(frozen=True)
class LoggedQuestion:
    id: int
    company_id: UUID
    asked_at: float
    session_id: str | None
    conversation_id: UUID | None
    user_id: UUID | None
    message_id: UUID | None
    question: str
    answered: bool
    sources: list[str]
    response_ms: float | None
    failed: bool
    is_demo: bool
    embedding: np.ndarray | None


def _to_datetime(ts: float | datetime | None) -> datetime:
    if ts is None:
        return datetime.now(timezone.utc)
    if isinstance(ts, datetime):
        return ts if ts.tzinfo is not None else ts.replace(tzinfo=timezone.utc)
    return datetime.fromtimestamp(float(ts), tz=timezone.utc)


def _to_logged(row: QuestionLog) -> LoggedQuestion:
    return LoggedQuestion(
        id=int(row.id),
        company_id=row.company_id,
        asked_at=row.asked_at.timestamp(),
        session_id=str(row.conversation_id) if row.conversation_id is not None else None,
        conversation_id=row.conversation_id,
        user_id=row.user_id,
        message_id=row.message_id,
        question=row.question,
        answered=bool(row.answered),
        sources=list(row.sources or []),
        response_ms=row.response_ms,
        failed=bool(row.failed),
        is_demo=bool(row.is_demo),
        embedding=_from_blob(row.embedding),
    )


def record_question(
    question: str,
    *,
    company_id: UUID,
    conversation_id: UUID | None = None,
    user_id: UUID | None = None,
    message_id: UUID | None = None,
    sources: list[str],
    response_ms: float | None,
    failed: bool = False,
    asked_at: float | datetime | None = None,
    is_demo: bool = False,
    embedding: np.ndarray | None = None,
    actor_role: str = UserRole.CUSTOMER,
) -> int | None:
    """Store one company-scoped question in PostgreSQL.

    Uses INSERT without RETURNING for customer writes so PostgreSQL keeps
    `question_logs` 100% unreadable by customers under RLS.
    """
    values = {
        "company_id": company_id,
        "conversation_id": conversation_id,
        "user_id": user_id,
        "message_id": message_id,
        "asked_at": _to_datetime(asked_at),
        "question": question,
        "answered": bool(sources) and not failed,
        "source_count": len(sources),
        "sources": list(sources),
        "response_ms": response_ms,
        "failed": failed,
        "is_demo": is_demo,
        "embedding": _to_blob(embedding),
    }
    with SessionLocal() as db:
        set_rls_context(
            db,
            role=actor_role,
            company_id=company_id,
            user_id=user_id,
        )
        if actor_role == UserRole.ADMIN:
            stmt = insert(QuestionLog.__table__).values(**values).returning(QuestionLog.id)
            row_id = db.execute(stmt).scalar_one()
            db.commit()
            return int(row_id)
        db.execute(insert(QuestionLog.__table__).inline().values(**values))
        db.commit()
        return None


def fetch_questions(
    company_id: UUID,
    since: float,
    until: float | None = None,
    *,
    admin_id: UUID | None = None,
) -> list[LoggedQuestion]:
    """Fetch logged questions for ONE company within [since, until)."""
    since_dt = _to_datetime(since)
    until_dt = _to_datetime(until) if until is not None else None

    with SessionLocal() as db:
        set_rls_context(
            db,
            role=UserRole.ADMIN,
            company_id=company_id,
            user_id=admin_id,
        )
        stmt = select(QuestionLog).where(
            QuestionLog.company_id == company_id,
            QuestionLog.asked_at >= since_dt,
        )
        if until_dt is not None:
            stmt = stmt.where(QuestionLog.asked_at < until_dt)
        stmt = stmt.order_by(QuestionLog.asked_at.asc(), QuestionLog.id.asc())
        rows = list(db.execute(stmt).scalars())
    return [_to_logged(r) for r in rows]


def save_embeddings(
    company_id: UUID,
    vectors: dict[int, np.ndarray],
    *,
    admin_id: UUID | None = None,
) -> None:
    """Persist computed embeddings for one company's question_logs rows."""
    if not vectors:
        return
    with SessionLocal() as db:
        set_rls_context(
            db,
            role=UserRole.ADMIN,
            company_id=company_id,
            user_id=admin_id,
        )
        for row_id, vector in vectors.items():
            db.execute(
                update(QuestionLog)
                .where(
                    QuestionLog.id == row_id,
                    QuestionLog.company_id == company_id,
                )
                .values(embedding=_to_blob(vector))
            )
        db.commit()


def delete_demo_questions(
    company_id: UUID,
    *,
    admin_id: UUID | None = None,
) -> int:
    """Remove only this company's demo questions (is_demo=True)."""
    with SessionLocal() as db:
        set_rls_context(
            db,
            role=UserRole.ADMIN,
            company_id=company_id,
            user_id=admin_id,
        )
        result = db.execute(
            delete(QuestionLog).where(
                QuestionLog.company_id == company_id,
                QuestionLog.is_demo.is_(True),
            )
        )
        db.commit()
        return int(result.rowcount or 0)


def ensure_embeddings(
    company_id: UUID,
    questions: list[LoggedQuestion],
    *,
    admin_id: UUID | None = None,
) -> list[LoggedQuestion]:
    """Embed any questions missing a vector and persist the result for this company."""
    missing = [q for q in questions if q.embedding is None]
    if not missing:
        return questions

    computed: dict[int, np.ndarray] = {}
    for start in range(0, len(missing), EMBED_BATCH_SIZE):
        batch = missing[start : start + EMBED_BATCH_SIZE]
        try:
            vectors = ml_embeddings.embed_for_clustering([q.question for q in batch])
        except Exception:
            logger.exception(
                "Embedding %d logged questions failed; they'll be retried next run.",
                len(batch),
            )
            break
        computed.update({q.id: vector for q, vector in zip(batch, vectors)})

    save_embeddings(company_id, computed, admin_id=admin_id)
    return [
        q
        if q.embedding is not None or q.id not in computed
        else _with_embedding(q, computed[q.id])
        for q in questions
    ]


def _with_embedding(question: LoggedQuestion, vector: np.ndarray) -> LoggedQuestion:
    return LoggedQuestion(**{**question.__dict__, "embedding": vector})


def _to_blob(vector: np.ndarray | None) -> bytes | None:
    return None if vector is None else np.asarray(vector, dtype=np.float32).tobytes()


def _from_blob(blob: bytes | None) -> np.ndarray | None:
    return None if blob is None else np.frombuffer(blob, dtype=np.float32)
