"""Phase 4 end-to-end tests: company-scoped PostgreSQL analytics & Admin Conversation Browser."""

from __future__ import annotations

import uuid

import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

from app.core.security import hash_password
from app.db.models import Company, User, UserRole
from app.db.session import SessionLocal
from app.main import app
from app.ml import embeddings as ml_embeddings
from app.models.schemas import Source
from app.services import analytics_service, question_log
from app.services.chat_service import ChatService, RAGAnswer


def _auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _deterministic_embed(texts: list[str]) -> np.ndarray:
    vectors = np.zeros((len(texts), 32), dtype=np.float32)
    for i, text in enumerate(texts):
        rng = np.random.default_rng(abs(hash(text)) % (2**32))
        v = rng.normal(size=32).astype(np.float32)
        vectors[i] = v / max(float(np.linalg.norm(v)), 1e-9)
    return vectors


@pytest.fixture()
def phase4_env(monkeypatch):
    tag = uuid.uuid4().hex[:8]
    super_email = f"super-p4-{tag}@platform.local"
    super_password = "SuperPassword123!"

    monkeypatch.setattr(ml_embeddings, "embed_for_clustering", _deterministic_embed)
    monkeypatch.setattr(
        ChatService,
        "ask",
        lambda self, message, *, company_id, history=None: RAGAnswer(
            answer=f"Answer for: {message}",
            sources=[Source(filename="guide.pdf", page=1, snippet="Relevant policy text")],
        ),
    )
    analytics_service.invalidate_cache()

    created_company_ids: list[uuid.UUID] = []
    with SessionLocal() as db:
        super_admin = User(
            company_id=None,
            email=super_email,
            password_hash=hash_password(super_password),
            full_name="Phase4 Super",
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

        slug_a = f"p4-acme-{tag}"
        slug_b = f"p4-beta-{tag}"
        comp_a = client.post(
            "/super-admin/companies",
            headers=super_headers,
            json={"name": "P4 Acme", "slug": slug_a},
        ).json()
        comp_b = client.post(
            "/super-admin/companies",
            headers=super_headers,
            json={"name": "P4 Beta", "slug": slug_b},
        ).json()
        created_company_ids.extend([uuid.UUID(comp_a["id"]), uuid.UUID(comp_b["id"])])

        # Two admins for Company A, one admin for Company B
        for email, name, comp in (
            (f"a1-{tag}@acme.com", "Acme Admin 1", comp_a),
            (f"a2-{tag}@acme.com", "Acme Admin 2", comp_a),
            (f"b1-{tag}@beta.com", "Beta Admin 1", comp_b),
        ):
            client.post(
                f"/super-admin/companies/{comp['id']}/admins",
                headers=super_headers,
                json={"email": email, "password": "AdminPassword123!", "full_name": name},
            )

        a1_headers = _auth_header(
            client.post(
                "/auth/login",
                json={"email": f"a1-{tag}@acme.com", "password": "AdminPassword123!"},
            ).json()["access_token"]
        )
        a2_headers = _auth_header(
            client.post(
                "/auth/login",
                json={"email": f"a2-{tag}@acme.com", "password": "AdminPassword123!"},
            ).json()["access_token"]
        )
        b1_headers = _auth_header(
            client.post(
                "/auth/login",
                json={"email": f"b1-{tag}@beta.com", "password": "AdminPassword123!"},
            ).json()["access_token"]
        )

        yield {
            "client": client,
            "super_headers": super_headers,
            "a1_headers": a1_headers,
            "a2_headers": a2_headers,
            "b1_headers": b1_headers,
            "comp_a": comp_a,
            "comp_b": comp_b,
            "slug_a": slug_a,
            "slug_b": slug_b,
        }

    analytics_service.invalidate_cache()
    with SessionLocal() as db:
        if created_company_ids:
            db.execute(delete(Company).where(Company.id.in_(created_company_ids)))
        db.execute(delete(User).where(User.id == super_admin_id))
        db.commit()


def test_admin_endpoints_block_non_company_admins(phase4_env):
    client: TestClient = phase4_env["client"]
    super_headers = phase4_env["super_headers"]
    visitor_headers = _auth_header(
        client.post(f"/c/{phase4_env['slug_a']}/visitor").json()["access_token"]
    )

    for path in ("/admin/analytics", "/admin/conversations", "/admin/company"):
        assert client.get(path).status_code == 401
        assert client.get(path, headers=super_headers).status_code == 403
        assert client.get(path, headers=visitor_headers).status_code == 403


def test_scoped_analytics_and_demo_deletion_isolated_per_company(phase4_env):
    client: TestClient = phase4_env["client"]
    a1_headers = phase4_env["a1_headers"]
    b1_headers = phase4_env["b1_headers"]
    slug_a = phase4_env["slug_a"]
    slug_b = phase4_env["slug_b"]

    # Visitor on Company A asks a question -> logged under Company A
    va_headers = _auth_header(client.post(f"/c/{slug_a}/visitor").json()["access_token"])
    chat_a = client.post(
        f"/c/{slug_a}/chat",
        headers=va_headers,
        json={"message": "Acme shipping delay question"},
    )
    assert chat_a.status_code == 200
    conv_a_id = chat_a.json()["conversation_id"]

    # Visitor on Company B asks a question -> logged under Company B
    vb_headers = _auth_header(client.post(f"/c/{slug_b}/visitor").json()["access_token"])
    chat_b = client.post(
        f"/c/{slug_b}/chat",
        headers=vb_headers,
        json={"message": "Beta billing invoice question"},
    )
    assert chat_b.status_code == 200

    # Company A analytics contains ONLY Company A's question & conversation_id
    an_a = client.get("/admin/analytics?days=7", headers=a1_headers)
    assert an_a.status_code == 200
    body_a = an_a.json()
    assert body_a["summary"]["total_questions"] == 1
    assert body_a["recent_questions"][0]["question"] == "Acme shipping delay question"
    assert body_a["recent_questions"][0]["conversation_id"] == conv_a_id

    # Company B analytics contains ONLY Company B's question
    an_b = client.get("/admin/analytics?days=7", headers=b1_headers)
    assert an_b.status_code == 200
    body_b = an_b.json()
    assert body_b["summary"]["total_questions"] == 1
    assert body_b["recent_questions"][0]["question"] == "Beta billing invoice question"

    # Seed demo questions in BOTH companies; deleting Company A's demo leaves Company B intact
    question_log.record_question(
        "Demo A",
        company_id=uuid.UUID(phase4_env["comp_a"]["id"]),
        sources=["demo.pdf"],
        response_ms=200.0,
        is_demo=True,
        actor_role=UserRole.ADMIN,
    )
    question_log.record_question(
        "Demo B",
        company_id=uuid.UUID(phase4_env["comp_b"]["id"]),
        sources=["demo.pdf"],
        response_ms=200.0,
        is_demo=True,
        actor_role=UserRole.ADMIN,
    )

    del_a = client.delete("/admin/analytics/demo-questions", headers=a1_headers)
    assert del_a.status_code == 200
    assert del_a.json()["deleted_questions"] == 1

    # Company B still has 2 questions (1 real + 1 demo)
    an_b2 = client.get("/admin/analytics?days=7", headers=b1_headers).json()
    assert an_b2["summary"]["total_questions"] == 2


def test_admin_conversation_browser_and_company_profile(phase4_env):
    client: TestClient = phase4_env["client"]
    a1_headers = phase4_env["a1_headers"]
    a2_headers = phase4_env["a2_headers"]
    b1_headers = phase4_env["b1_headers"]
    slug_a = phase4_env["slug_a"]
    slug_b = phase4_env["slug_b"]

    # Two distinct visitors on Company A + one visitor on Company B
    v_a1_headers = _auth_header(
        client.post(f"/c/{slug_a}/visitor", json={"display_name": "Visitor One"}).json()["access_token"]
    )
    v_a2_headers = _auth_header(
        client.post(f"/c/{slug_a}/visitor", json={"display_name": "Visitor Two"}).json()["access_token"]
    )
    v_b1_headers = _auth_header(
        client.post(f"/c/{slug_b}/visitor", json={"display_name": "Beta Visitor"}).json()["access_token"]
    )

    c_a1 = client.post(
        f"/c/{slug_a}/chat",
        headers=v_a1_headers,
        json={"message": "How do I track my shipping?"},
    ).json()
    client.patch(
        f"/c/{slug_a}/messages/{c_a1['assistant_message_id']}/feedback",
        headers=v_a1_headers,
        json={"feedback": "up"},
    )
    c_a2 = client.post(
        f"/c/{slug_a}/chat",
        headers=v_a2_headers,
        json={"message": "Can I get a refund?"},
    ).json()
    c_b1 = client.post(
        f"/c/{slug_b}/chat",
        headers=v_b1_headers,
        json={"message": "Beta secret chat"},
    ).json()

    # BOTH Acme Admin 1 and Acme Admin 2 see ALL Company A conversations, ZERO Company B!
    for headers in (a1_headers, a2_headers):
        res = client.get("/admin/conversations", headers=headers)
        assert res.status_code == 200
        data = res.json()
        assert data["total"] == 2
        assert {c["id"] for c in data["conversations"]} == {
            c_a1["conversation_id"],
            c_a2["conversation_id"],
        }

    # Search filter works within Company A
    search_res = client.get("/admin/conversations?search=shipping", headers=a1_headers).json()
    assert search_res["total"] == 1
    assert search_res["conversations"][0]["id"] == c_a1["conversation_id"]
    assert search_res["conversations"][0]["visitor_name"] == "Visitor One"

    # Company A Admin can inspect full thread (messages, sources, feedback)
    detail = client.get(f"/admin/conversations/{c_a1['conversation_id']}", headers=a2_headers)
    assert detail.status_code == 200
    d_body = detail.json()
    assert d_body["visitor_name"] == "Visitor One"
    assert len(d_body["messages"]) == 2
    assert d_body["messages"][1]["feedback"] == "up"
    assert d_body["messages"][1]["sources"][0]["filename"] == "guide.pdf"

    # Company A Admin CANNOT open Company B's conversation (404 via RLS + filter)
    assert client.get(f"/admin/conversations/{c_b1['conversation_id']}", headers=a1_headers).status_code == 404

    # Company B Admin sees ONLY Company B's conversation
    b_list = client.get("/admin/conversations", headers=b1_headers).json()
    assert b_list["total"] == 1
    assert b_list["conversations"][0]["id"] == c_b1["conversation_id"]

    # /admin/company returns company info, /c/{slug} link, and BOTH Acme admins
    comp_info = client.get("/admin/company", headers=a1_headers)
    assert comp_info.status_code == 200
    info = comp_info.json()
    assert info["slug"] == slug_a
    assert info["chat_url_path"] == f"/c/{slug_a}"
    assert len(info["admins"]) == 2
