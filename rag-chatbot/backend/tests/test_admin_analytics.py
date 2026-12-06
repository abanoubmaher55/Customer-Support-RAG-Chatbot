"""End-to-end tests for question logging and GET /admin/analytics.

Gemini is replaced by a deterministic bag-of-words embedder, so these run
offline and don't spend API quota.
"""

import hashlib
import re
import time

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app
from app.ml import embeddings as ml_embeddings
from app.ml import topic_labels
from app.services import analytics_service, question_log

DIM = 64
THEMES = {
    "Shipping delays": ["my delivery is late", "package delayed again", "shipping delay order late", "late delivery parcel"],
    "Refunds": ["refund not received", "when will my refund come", "refund money back card", "refund status please"],
    "Password reset": ["forgot password reset", "password reset email missing", "cannot login password", "reset my password"],
}


# Like a real embedding model, synonyms share a direction ("concept"); every word
# also adds a small word-specific component so phrasings aren't identical.
CONCEPTS = {
    "shipping": {"late", "delivery", "delayed", "delay", "package", "parcel", "shipping", "order"},
    "refund": {"refund", "money", "back", "card", "received", "status"},
    "account": {"password", "reset", "login", "forgot", "email", "missing", "cannot"},
}


def _direction(token: str) -> np.ndarray:
    seed = int(hashlib.md5(token.encode()).hexdigest(), 16) % (2**32)
    return np.random.default_rng(seed).normal(size=DIM)


def fake_embed(texts: list[str]) -> np.ndarray:
    vectors = np.zeros((len(texts), DIM), dtype=np.float32)
    for row, text in enumerate(texts):
        for word in re.findall(r"[a-z]+", text.lower()):
            concept = next((name for name, words in CONCEPTS.items() if word in words), None)
            vectors[row] += (_direction(concept) if concept else 0) + 0.35 * _direction(word)
    return vectors / np.clip(np.linalg.norm(vectors, axis=1, keepdims=True), 1e-9, None)


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "analytics_db_path", str(tmp_path / "questions.sqlite3"))
    monkeypatch.setattr(ml_embeddings, "embed_for_clustering", fake_embed)
    monkeypatch.setattr(topic_labels, "_ask_llm", lambda topics, texts: (_ for _ in ()).throw(RuntimeError("offline")))
    analytics_service.invalidate_cache()
    with TestClient(app) as test_client:
        yield test_client
    analytics_service.invalidate_cache()


def seed(per_theme_now: dict[str, int], per_theme_before: dict[str, int]):
    now = time.time()
    for period, counts, start, span in (("now", per_theme_now, now - 5 * 86400, 5), ("before", per_theme_before, now - 13 * 86400, 5)):
        for theme, count in counts.items():
            phrases = THEMES[theme]
            for i in range(count):
                question_log.record_question(
                    phrases[i % len(phrases)] + f" #{period}{i}",
                    session_id=f"s-{theme}-{i % 4}",
                    sources=[] if theme == "Password reset" and i % 2 else ["faq.md"],
                    response_ms=1000 + i,
                    asked_at=start + (i / max(1, count)) * span * 86400,
                )


def test_chat_questions_are_logged(client):
    response = client.post("/chat", json={"message": "Where is my parcel?", "session_id": "abc"})
    assert response.status_code == 200

    rows = question_log.fetch_questions(0)
    assert [r.question for r in rows] == ["Where is my parcel?"]
    assert rows[0].session_id == "abc"
    assert rows[0].embedding is not None and rows[0].embedding.shape == (DIM,)
    assert rows[0].answered is True  # the mock answer cites a source


def test_not_enough_questions(client):
    seed({"Shipping delays": 3}, {})
    body = client.get("/admin/analytics", params={"days": 7}).json()

    assert body["summary"]["total_questions"] == 3
    assert body["topic_clusters"]["status"] == "not_enough_data"
    assert body["topics"] == []


def test_topics_shares_and_trend(client):
    seed(
        {"Shipping delays": 30, "Refunds": 15, "Password reset": 15},
        {"Shipping delays": 10, "Refunds": 15, "Password reset": 15},
    )
    body = client.get("/admin/analytics", params={"days": 7, "tz_offset_minutes": -120}).json()
    report = body["topic_clusters"]

    assert body["summary"]["total_questions"] == 60
    assert len(body["daily"]) == 7 and len(body["hourly"]) == 24
    assert report["status"] == "ok"
    assert report["method"] in {"hdbscan", "kmeans"}
    assert report["label_source"] == "keywords"  # LLM is offline in this test

    top = report["topics"][0]
    assert any(word in " ".join(top["keywords"]) for word in ("late", "delay", "delivery", "shipping"))
    assert top["share"] == pytest.approx(0.5, abs=0.12)
    # Shipping rose from 25% (10 of 40) the week before.
    assert top["previous_share"] == pytest.approx(0.25, abs=0.12)
    assert report["insight"].startswith(f"{round(top['share'] * 100)}% of customer questions this week")
    assert "up from" in report["insight"]

    assert len(report["points"]) == 60
    assert all(0 <= p["x"] <= 1 and 0 <= p["y"] <= 1 for p in report["points"])
    # The simple topic list mirrors the clusters.
    assert [t["topic"] for t in body["topics"]] == [t["label"] for t in report["topics"]]
    # Unanswered password questions show up as knowledge gaps.
    assert any("password" in q["question"] or "login" in q["question"] for q in body["unanswered_questions"])


def test_demo_questions_can_be_removed(client):
    question_log.record_question("demo q", session_id=None, sources=[], response_ms=1, is_demo=True)
    question_log.record_question("real q", session_id=None, sources=[], response_ms=1)

    response = client.delete("/admin/analytics/demo-questions")

    assert response.json() == {"status": "ok", "deleted_questions": 1}
    assert [r.question for r in question_log.fetch_questions(0)] == ["real q"]
