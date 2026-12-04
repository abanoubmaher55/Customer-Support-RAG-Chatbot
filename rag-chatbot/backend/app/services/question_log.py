"""Customer question log for the admin analytics.

Every question sent to POST /chat is recorded here (text, time, whether it was
answered from documents, which sources were cited, latency). Embeddings for
topic clustering are filled in lazily, so a failing embedding call never loses
a question: rows without an embedding are embedded the next time analytics run.
"""

import json
import logging
import sqlite3
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from google import genai
from google.genai import types

from app.core.config import settings

logger = logging.getLogger(__name__)

EMBED_BATCH_SIZE = 100

_SCHEMA = """
CREATE TABLE IF NOT EXISTS questions (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    asked_at      REAL    NOT NULL,          -- unix seconds (UTC)
    session_id    TEXT,
    question      TEXT    NOT NULL,
    answered      INTEGER NOT NULL,          -- 1 when the answer cited at least one source
    source_count  INTEGER NOT NULL DEFAULT 0,
    sources       TEXT    NOT NULL DEFAULT '[]',  -- JSON list of cited filenames
    response_ms   REAL,
    failed        INTEGER NOT NULL DEFAULT 0,     -- 1 when /chat returned an error
    is_demo       INTEGER NOT NULL DEFAULT 0,     -- rows from scripts/seed_demo_questions.py
    embedding     BLOB                            -- float32, L2-normalised; NULL until embedded
);
CREATE INDEX IF NOT EXISTS idx_questions_asked_at ON questions(asked_at);
"""

_init_lock = threading.Lock()
_initialised: set[str] = set()


@dataclass(frozen=True)
class LoggedQuestion:
    id: int
    asked_at: float
    session_id: str | None
    question: str
    answered: bool
    sources: list[str]
    response_ms: float | None
    failed: bool
    is_demo: bool
    embedding: np.ndarray | None


@contextmanager
def _connect() -> Iterator[sqlite3.Connection]:
    path = settings.analytics_db_path
    with _init_lock:
        if path not in _initialised:
            Path(path).parent.mkdir(parents=True, exist_ok=True)
            with sqlite3.connect(path) as conn:
                conn.execute("PRAGMA journal_mode=WAL")
                conn.executescript(_SCHEMA)
            _initialised.add(path)
    conn = sqlite3.connect(path, timeout=10)
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def record_question(
    question: str,
    *,
    session_id: str | None,
    sources: list[str],
    response_ms: float | None,
    failed: bool = False,
    asked_at: float | None = None,
    is_demo: bool = False,
    embedding: np.ndarray | None = None,
) -> int:
    """Store one question; returns its row id. Never raises into the caller's request."""
    with _connect() as conn:
        cursor = conn.execute(
            "INSERT INTO questions (asked_at, session_id, question, answered, source_count, sources,"
            " response_ms, failed, is_demo, embedding) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                asked_at if asked_at is not None else time.time(),
                session_id,
                question,
                int(bool(sources) and not failed),
                len(sources),
                json.dumps(sources),
                response_ms,
                int(failed),
                int(is_demo),
                _to_blob(embedding),
            ),
        )
        return int(cursor.lastrowid)


def fetch_questions(since: float, until: float | None = None) -> list[LoggedQuestion]:
    query = (
        "SELECT id, asked_at, session_id, question, answered, sources, response_ms, failed, is_demo, embedding"
        " FROM questions WHERE asked_at >= ?"
    )
    params: list[float] = [since]
    if until is not None:
        query += " AND asked_at < ?"
        params.append(until)
    query += " ORDER BY asked_at"
    with _connect() as conn:
        rows = conn.execute(query, params).fetchall()
    return [
        LoggedQuestion(
            id=row[0],
            asked_at=row[1],
            session_id=row[2],
            question=row[3],
            answered=bool(row[4]),
            sources=json.loads(row[5] or "[]"),
            response_ms=row[6],
            failed=bool(row[7]),
            is_demo=bool(row[8]),
            embedding=_from_blob(row[9]),
        )
        for row in rows
    ]


def save_embeddings(vectors: dict[int, np.ndarray]) -> None:
    if not vectors:
        return
    with _connect() as conn:
        conn.executemany(
            "UPDATE questions SET embedding = ? WHERE id = ?",
            [(_to_blob(vector), row_id) for row_id, vector in vectors.items()],
        )


def delete_demo_questions() -> int:
    with _connect() as conn:
        return conn.execute("DELETE FROM questions WHERE is_demo = 1").rowcount


def ensure_embeddings(questions: list[LoggedQuestion]) -> list[LoggedQuestion]:
    """Embed any questions that don't have a vector yet and persist the result.

    Returns the questions with embeddings filled in. Questions that still can't
    be embedded (API down, quota) come back unchanged with embedding=None.
    """
    missing = [q for q in questions if q.embedding is None]
    if not missing:
        return questions

    computed: dict[int, np.ndarray] = {}
    for start in range(0, len(missing), EMBED_BATCH_SIZE):
        batch = missing[start : start + EMBED_BATCH_SIZE]
        try:
            vectors = embed_for_clustering([q.question for q in batch])
        except Exception:
            logger.exception("Embedding %d logged questions failed; they'll be retried next run.", len(batch))
            break
        computed.update({q.id: vector for q, vector in zip(batch, vectors)})

    save_embeddings(computed)
    return [
        q if q.embedding is not None or q.id not in computed else _with_embedding(q, computed[q.id])
        for q in questions
    ]


def embed_for_clustering(texts: list[str]) -> np.ndarray:
    """Gemini embeddings tuned for clustering, truncated (MRL) and re-normalised."""
    client = genai.Client(api_key=settings.gemini_api_key or None)
    response = client.models.embed_content(
        model=settings.gemini_embedding_model,
        contents=texts,
        config=types.EmbedContentConfig(
            task_type="CLUSTERING",
            output_dimensionality=settings.question_embedding_dim,
        ),
    )
    matrix = np.asarray([item.values for item in response.embeddings], dtype=np.float32)
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    return matrix / np.clip(norms, 1e-12, None)


def _with_embedding(question: LoggedQuestion, vector: np.ndarray) -> LoggedQuestion:
    return LoggedQuestion(**{**question.__dict__, "embedding": vector})


def _to_blob(vector: np.ndarray | None) -> bytes | None:
    return None if vector is None else np.asarray(vector, dtype=np.float32).tobytes()


def _from_blob(blob: bytes | None) -> np.ndarray | None:
    return None if blob is None else np.frombuffer(blob, dtype=np.float32)
