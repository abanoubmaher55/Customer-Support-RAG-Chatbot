"""Phase 3 end-to-end tests: Admin KB Postgres/Chroma sync & zero-login persistent chat."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.core.security import hash_password
from app.db.models import Company, DocumentRecord, User, UserRole
from app.db.session import SessionLocal
from app.main import app
from app.models.schemas import Source
from app.routers import chat as chat_router
from app.services import index_service as index_service_module
from app.services.chat_service import ChatService, RAGAnswer


def _auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


class _FakeVectorStore:
    """In-memory Chroma stand-in that honors metadata `where` filters."""

    def __init__(self) -> None:
        self.items: dict[str, tuple[str, dict]] = {}

    @staticmethod
    def _matches(meta: dict, where: dict | None) -> bool:
        if not where:
            return True
        if "$and" in where:
            return all(_FakeVectorStore._matches(meta, cond) for cond in where["$and"])
        return all(meta.get(k) == v for k, v in where.items())

    def add_documents(self, documents, ids) -> None:
        for doc, doc_id in zip(documents, ids):
            self.items[doc_id] = (doc.page_content, dict(doc.metadata))

    def get(self, where=None, include=None):
        matched_ids = []
        matched_metas = []
        for doc_id, (_content, meta) in self.items.items():
            if self._matches(meta, where):
                matched_ids.append(doc_id)
                matched_metas.append(meta)
        return {"ids": matched_ids, "metadatas": matched_metas}

    def delete(self, ids) -> None:
        for doc_id in ids:
            self.items.pop(doc_id, None)


@pytest.fixture()
def phase3_env(monkeypatch):
    """Provision two companies, their admins, and fake vectorstore/RAG for offline tests."""
    tag = uuid.uuid4().hex[:8]
    super_email = f"super-p3-{tag}@platform.local"
    super_password = "SuperPassword123!"
    fake_store = _FakeVectorStore()

    monkeypatch.setattr(index_service_module, "get_vectorstore", lambda: fake_store)
    monkeypatch.setattr(chat_router, "_log_question", lambda *args, **kwargs: None)

    created_company_ids: list[uuid.UUID] = []
    with SessionLocal() as db:
        super_admin = User(
            company_id=None,
            email=super_email,
            password_hash=hash_password(super_password),
            full_name="Phase3 Super",
            role=UserRole.SUPER_ADMIN,
            is_active=True,
        )
        db.add(super_admin)
        db.commit()
        super_admin_id = super_admin.id

    with TestClient(app) as client:
        super_tokens = client.post(
            "/auth/login",
            json={"email": super_email, "password": super_password},
        ).json()
        super_headers = _auth_header(super_tokens["access_token"])

        slug_a = f"p3-acme-{tag}"
        slug_b = f"p3-beta-{tag}"
        comp_a = client.post(
            "/super-admin/companies",
            headers=super_headers,
            json={"name": "P3 Acme", "slug": slug_a},
        ).json()
        comp_b = client.post(
            "/super-admin/companies",
            headers=super_headers,
            json={"name": "P3 Beta", "slug": slug_b},
        ).json()
        created_company_ids.extend([uuid.UUID(comp_a["id"]), uuid.UUID(comp_b["id"])])

        client.post(
            f"/super-admin/companies/{comp_a['id']}/admins",
            headers=super_headers,
            json={"email": f"adm-a-{tag}@acme.com", "password": "AdminPassword123!", "full_name": "Admin A"},
        )
        client.post(
            f"/super-admin/companies/{comp_b['id']}/admins",
            headers=super_headers,
            json={"email": f"adm-b-{tag}@beta.com", "password": "AdminPassword123!", "full_name": "Admin B"},
        )

        admin_a_tokens = client.post(
            "/auth/login",
            json={"email": f"adm-a-{tag}@acme.com", "password": "AdminPassword123!"},
        ).json()
        admin_b_tokens = client.post(
            "/auth/login",
            json={"email": f"adm-b-{tag}@beta.com", "password": "AdminPassword123!"},
        ).json()

        yield {
            "client": client,
            "fake_store": fake_store,
            "super_headers": super_headers,
            "admin_a_headers": _auth_header(admin_a_tokens["access_token"]),
            "admin_b_headers": _auth_header(admin_b_tokens["access_token"]),
            "admin_a_id": admin_a_tokens["user"]["id"],
            "comp_a": comp_a,
            "comp_b": comp_b,
            "slug_a": slug_a,
            "slug_b": slug_b,
        }

    with SessionLocal() as db:
        if created_company_ids:
            db.execute(delete(Company).where(Company.id.in_(created_company_ids)))
        db.execute(delete(User).where(User.id == super_admin_id))
        db.commit()


def test_knowledge_base_admin_only_and_postgres_chroma_sync(phase3_env):
    client: TestClient = phase3_env["client"]
    fake_store: _FakeVectorStore = phase3_env["fake_store"]
    admin_a_headers = phase3_env["admin_a_headers"]
    admin_b_headers = phase3_env["admin_b_headers"]
    super_headers = phase3_env["super_headers"]
    comp_a_id = phase3_env["comp_a"]["id"]
    comp_b_id = phase3_env["comp_b"]["id"]

    # Visitor & super_admin are blocked from /index/*
    visitor_tokens = client.post(f"/c/{phase3_env['slug_a']}/visitor").json()
    visitor_headers = _auth_header(visitor_tokens["access_token"])

    for forbidden_headers in (super_headers, visitor_headers):
        assert client.get("/index/status", headers=forbidden_headers).status_code == 403
        assert client.get("/index/documents", headers=forbidden_headers).status_code == 403
        assert (
            client.post(
                "/index/upload",
                headers=forbidden_headers,
                files=[("files", ("faq.txt", b"Hello world", "text/plain"))],
            ).status_code
            == 403
        )

    # Admin A uploads policy.txt -> stored in both Postgres & Chroma with company_id + document_id
    up_a = client.post(
        "/index/upload",
        headers=admin_a_headers,
        files=[("files", ("policy.txt", b"Acme returns are accepted within 14 days.", "text/plain"))],
    )
    assert up_a.status_code == 200
    assert up_a.json() == {"status": "ok", "indexed_count": 1, "filenames": ["policy.txt"]}

    # Re-uploading identical content skips re-embedding
    up_a_again = client.post(
        "/index/upload",
        headers=admin_a_headers,
        files=[("files", ("policy.txt", b"Acme returns are accepted within 14 days.", "text/plain"))],
    )
    assert up_a_again.status_code == 200
    assert up_a_again.json()["indexed_count"] == 0

    # Admin B uploads same filename policy.txt -> completely isolated
    up_b = client.post(
        "/index/upload",
        headers=admin_b_headers,
        files=[("files", ("policy.txt", b"Beta returns are accepted within 30 days.", "text/plain"))],
    )
    assert up_b.status_code == 200
    assert up_b.json()["indexed_count"] == 1

    # Verify Postgres registry + Chroma metadata
    docs_a = client.get("/index/documents", headers=admin_a_headers).json()["documents"]
    assert len(docs_a) == 1
    assert docs_a[0]["filename"] == "policy.txt"
    assert docs_a[0]["uploaded_by"] == phase3_env["admin_a_id"]
    assert docs_a[0]["chunks"] >= 1

    status_a = client.get("/index/status", headers=admin_a_headers).json()
    assert status_a["total_documents"] == 1
    assert status_a["total_chunks"] == docs_a[0]["chunks"]

    # Verify Chroma chunks carry both company_id and document_id
    chroma_a = fake_store.get(where={"company_id": comp_a_id})
    assert len(chroma_a["ids"]) == docs_a[0]["chunks"]
    assert all(m["document_id"] == docs_a[0]["id"] for m in chroma_a["metadatas"])

    # Admin A deletes policy.txt -> Company B's policy.txt stays intact!
    del_a = client.delete("/index/documents/policy.txt", headers=admin_a_headers)
    assert del_a.status_code == 200
    assert client.get("/index/status", headers=admin_a_headers).json()["total_documents"] == 0
    assert len(fake_store.get(where={"company_id": comp_a_id})["ids"]) == 0

    assert client.get("/index/status", headers=admin_b_headers).json()["total_documents"] == 1
    assert len(fake_store.get(where={"company_id": comp_b_id})["ids"]) >= 1

    # Admin B clears index -> wipes both Postgres & Chroma for Company B
    clear_b = client.delete("/index", headers=admin_b_headers)
    assert clear_b.status_code == 200
    assert client.get("/index/status", headers=admin_b_headers).json()["total_documents"] == 0
    with SessionLocal() as db:
        remaining = db.execute(
            select(DocumentRecord).where(DocumentRecord.company_id == uuid.UUID(comp_b_id))
        ).scalars().all()
        assert remaining == []


def test_persistent_chat_history_multi_turn_feedback_and_isolation(phase3_env, monkeypatch):
    client: TestClient = phase3_env["client"]
    slug_a = phase3_env["slug_a"]
    slug_b = phase3_env["slug_b"]

    captured_calls: list[dict] = []

    def fake_ask(self, message: str, *, company_id, history=None) -> RAGAnswer:
        captured_calls.append(
            {"message": message, "company_id": str(company_id), "history": list(history or [])}
        )
        return RAGAnswer(
            answer=f"Grounded reply to: {message}",
            sources=[Source(filename="policy.txt", page=None, snippet="14-day return policy")],
        )

    monkeypatch.setattr(ChatService, "ask", fake_ask)

    # Two independent anonymous visitors on Company A
    v1_headers = _auth_header(client.post(f"/c/{slug_a}/visitor").json()["access_token"])
    v2_headers = _auth_header(client.post(f"/c/{slug_a}/visitor").json()["access_token"])

    # Turn 1: starts a new conversation automatically
    turn1 = client.post(
        f"/c/{slug_a}/chat",
        headers=v1_headers,
        json={"message": "What is your return policy?"},
    )
    assert turn1.status_code == 200
    t1 = turn1.json()
    conv_id = t1["conversation_id"]
    assert t1["title"] == "What is your return policy?"
    assert t1["answer"] == "Grounded reply to: What is your return policy?"
    assert len(t1["sources"]) == 1
    assert captured_calls[-1]["company_id"] == phase3_env["comp_a"]["id"]
    assert captured_calls[-1]["history"] == []

    # Turn 2: continues the conversation and receives Turn 1 history from PostgreSQL
    turn2 = client.post(
        f"/c/{slug_a}/chat",
        headers=v1_headers,
        json={"message": "Does it cover electronics?", "conversation_id": conv_id},
    )
    assert turn2.status_code == 200
    t2 = turn2.json()
    assert t2["conversation_id"] == conv_id
    assert captured_calls[-1]["history"] == [
        ("What is your return policy?", "Grounded reply to: What is your return policy?")
    ]

    # Sidebar list shows 1 conversation with message_count == 4 (updated by PG trigger)
    convs = client.get(f"/c/{slug_a}/conversations", headers=v1_headers)
    assert convs.status_code == 200
    assert len(convs.json()["conversations"]) == 1
    assert convs.json()["conversations"][0]["message_count"] == 4

    # Full detail returns all 4 chronological messages
    detail = client.get(f"/c/{slug_a}/conversations/{conv_id}", headers=v1_headers)
    assert detail.status_code == 200
    msgs = detail.json()["messages"]
    assert [m["role"] for m in msgs] == ["user", "assistant", "user", "assistant"]

    # Feedback persists on assistant message and can be cleared
    fb = client.patch(
        f"/c/{slug_a}/messages/{t2['assistant_message_id']}/feedback",
        headers=v1_headers,
        json={"feedback": "up"},
    )
    assert fb.status_code == 200
    assert fb.json()["feedback"] == "up"

    fb_clear = client.patch(
        f"/c/{slug_a}/messages/{t2['assistant_message_id']}/feedback",
        headers=v1_headers,
        json={"feedback": None},
    )
    assert fb_clear.status_code == 200
    assert fb_clear.json()["feedback"] is None

    # Visitor 2 on SAME company cannot see, chat into, feedback, or delete Visitor 1's conversation
    assert client.get(f"/c/{slug_a}/conversations", headers=v2_headers).json()["conversations"] == []
    assert client.get(f"/c/{slug_a}/conversations/{conv_id}", headers=v2_headers).status_code == 404
    assert (
        client.post(
            f"/c/{slug_a}/chat",
            headers=v2_headers,
            json={"message": "Hijack?", "conversation_id": conv_id},
        ).status_code
        == 404
    )
    assert (
        client.patch(
            f"/c/{slug_a}/messages/{t2['assistant_message_id']}/feedback",
            headers=v2_headers,
            json={"feedback": "down"},
        ).status_code
        == 404
    )
    assert client.delete(f"/c/{slug_a}/conversations/{conv_id}", headers=v2_headers).status_code == 404

    # Visitor 1 on Company A is blocked from Company B with 403
    assert client.get(f"/c/{slug_b}/conversations", headers=v1_headers).status_code == 403
    assert (
        client.post(f"/c/{slug_b}/chat", headers=v1_headers, json={"message": "Hi"}).status_code
        == 403
    )

    # Visitor 1 deletes their own conversation
    deleted = client.delete(f"/c/{slug_a}/conversations/{conv_id}", headers=v1_headers)
    assert deleted.status_code == 200
    assert client.get(f"/c/{slug_a}/conversations", headers=v1_headers).json()["conversations"] == []
