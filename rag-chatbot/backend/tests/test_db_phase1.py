"""Phase 1 PostgreSQL verification tests: constraints, composite FKs, triggers, and RLS.

Requires a running PostgreSQL instance matching `settings.database_url` with
`alembic upgrade head` applied. Every test cleans up the companies/users it creates.
"""

from __future__ import annotations

import time
import uuid

import pytest
from sqlalchemy import delete, select, text
from sqlalchemy.exc import IntegrityError, ProgrammingError

from app.db.models import (
    Company,
    Conversation,
    DocumentRecord,
    Message,
    MessageRole,
    QuestionLog,
    User,
    UserRole,
)
from app.db.session import SessionLocal, set_rls_context
from scripts.seed_super_admin import seed_super_admin


@pytest.fixture()
def seeded_tenants():
    """Create two isolated companies, multiple admins, customers, docs, chats, and logs."""
    tag = uuid.uuid4().hex[:8]
    with SessionLocal() as db:
        super_admin = User(
            company_id=None,
            email=f"super-{tag}@example.com",
            password_hash="hashed",
            full_name="Test Super Admin",
            role=UserRole.SUPER_ADMIN,
        )
        db.add(super_admin)
        db.flush()

        comp_a = Company(name="Acme Corp", slug=f"acme-{tag}", created_by=super_admin.id)
        comp_b = Company(name="Beta LLC", slug=f"beta-{tag}", created_by=super_admin.id)
        db.add_all([comp_a, comp_b])
        db.flush()

        # Multiple admins for Company A + one admin for Company B.
        admin_a1 = User(
            company_id=comp_a.id,
            created_by=super_admin.id,
            email=f"admin1-{tag}@acme.com",
            password_hash="hashed",
            full_name="Acme Admin One",
            role=UserRole.ADMIN,
        )
        admin_a2 = User(
            company_id=comp_a.id,
            created_by=super_admin.id,
            email=f"admin2-{tag}@acme.com",
            password_hash="hashed",
            full_name="Acme Admin Two",
            role=UserRole.ADMIN,
        )
        admin_b1 = User(
            company_id=comp_b.id,
            created_by=super_admin.id,
            email=f"admin1-{tag}@beta.com",
            password_hash="hashed",
            full_name="Beta Admin One",
            role=UserRole.ADMIN,
        )

        # Same customer email across Company A and Company B must succeed!
        shared_email = f"customer-{tag}@gmail.com"
        cust_a1 = User(
            company_id=comp_a.id,
            email=shared_email,
            password_hash="hashed",
            full_name="Customer A1",
            role=UserRole.CUSTOMER,
        )
        cust_a2 = User(
            company_id=comp_a.id,
            email=f"customer2-{tag}@gmail.com",
            password_hash="hashed",
            full_name="Customer A2",
            role=UserRole.CUSTOMER,
        )
        cust_b1 = User(
            company_id=comp_b.id,
            email=shared_email.upper(),  # Different case, different company -> allowed
            password_hash="hashed",
            full_name="Customer B1",
            role=UserRole.CUSTOMER,
        )
        db.add_all([admin_a1, admin_a2, admin_b1, cust_a1, cust_a2, cust_b1])
        db.flush()

        doc_a = DocumentRecord(
            company_id=comp_a.id,
            uploaded_by=admin_a1.id,
            filename="policy.pdf",
            file_hash="a" * 64,
            file_size_bytes=1024,
            chunk_count=5,
            page_count=2,
            status="indexed",
        )
        doc_b = DocumentRecord(
            company_id=comp_b.id,
            uploaded_by=admin_b1.id,
            filename="policy.pdf",  # Same filename in different company -> allowed
            file_hash="b" * 64,
            file_size_bytes=2048,
            chunk_count=8,
            page_count=3,
            status="indexed",
        )
        db.add_all([doc_a, doc_b])

        conv_a1 = Conversation(company_id=comp_a.id, user_id=cust_a1.id, title="Order delay")
        conv_a2 = Conversation(company_id=comp_a.id, user_id=cust_a2.id, title="Refund")
        conv_b1 = Conversation(company_id=comp_b.id, user_id=cust_b1.id, title="Beta billing")
        db.add_all([conv_a1, conv_a2, conv_b1])
        db.flush()

        msg_a1 = Message(
            conversation_id=conv_a1.id,
            company_id=comp_a.id,
            role=MessageRole.USER,
            content="Where is my order?",
        )
        msg_a2 = Message(
            conversation_id=conv_a2.id,
            company_id=comp_a.id,
            role=MessageRole.USER,
            content="How do refunds work?",
        )
        msg_b1 = Message(
            conversation_id=conv_b1.id,
            company_id=comp_b.id,
            role=MessageRole.USER,
            content="Beta invoice help",
        )
        db.add_all([msg_a1, msg_a2, msg_b1])
        db.flush()

        qlog_a = QuestionLog(
            company_id=comp_a.id,
            conversation_id=conv_a1.id,
            user_id=cust_a1.id,
            message_id=msg_a1.id,
            question="Where is my order?",
            answered=True,
            source_count=1,
            sources=["policy.pdf"],
        )
        qlog_b = QuestionLog(
            company_id=comp_b.id,
            conversation_id=conv_b1.id,
            user_id=cust_b1.id,
            message_id=msg_b1.id,
            question="Beta invoice help",
            answered=False,
            source_count=0,
            sources=[],
        )
        db.add_all([qlog_a, qlog_b])
        db.commit()

        ids = {
            "super_admin_id": super_admin.id,
            "comp_a_id": comp_a.id,
            "comp_b_id": comp_b.id,
            "admin_a1_id": admin_a1.id,
            "admin_a2_id": admin_a2.id,
            "admin_b1_id": admin_b1.id,
            "cust_a1_id": cust_a1.id,
            "cust_a2_id": cust_a2.id,
            "cust_b1_id": cust_b1.id,
            "doc_a_id": doc_a.id,
            "doc_b_id": doc_b.id,
            "conv_a1_id": conv_a1.id,
            "conv_a2_id": conv_a2.id,
            "conv_b1_id": conv_b1.id,
            "qlog_a_id": qlog_a.id,
            "qlog_b_id": qlog_b.id,
            "shared_email": shared_email,
        }

    try:
        yield ids
    finally:
        with SessionLocal() as db:
            db.execute(delete(Company).where(Company.id.in_([ids["comp_a_id"], ids["comp_b_id"]])))
            db.execute(delete(User).where(User.id == ids["super_admin_id"]))
            db.commit()


def test_schema_constraints_and_composite_fks(seeded_tenants):
    ids = seeded_tenants

    # 1. Duplicate email (case-insensitive) within the SAME company must fail.
    with SessionLocal() as db:
        db.add(
            User(
                company_id=ids["comp_a_id"],
                email=ids["shared_email"].upper(),
                password_hash="hashed",
                full_name="Duplicate",
                role=UserRole.CUSTOMER,
            )
        )
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()

    # 2. Admin without company_id must fail role/company CHECK constraint.
    with SessionLocal() as db:
        db.add(
            User(
                company_id=None,
                email=f"bad-admin-{uuid.uuid4().hex[:6]}@example.com",
                password_hash="hashed",
                full_name="Invalid Admin",
                role=UserRole.ADMIN,
            )
        )
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()

    # 3. Composite FK prevents linking Company A customer to a Company B conversation.
    with SessionLocal() as db:
        db.add(
            Conversation(
                company_id=ids["comp_b_id"],
                user_id=ids["cust_a1_id"],  # belongs to Company A!
                title="Cross-tenant attack",
            )
        )
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()


def test_triggers_and_column_scoped_set_null(seeded_tenants):
    ids = seeded_tenants

    with SessionLocal() as db:
        conv = db.get(Conversation, ids["conv_a1_id"])
        assert conv is not None
        assert conv.message_count == 1
        old_updated_at = conv.updated_at

        time.sleep(0.05)
        reply = Message(
            conversation_id=conv.id,
            company_id=ids["comp_a_id"],
            role=MessageRole.ASSISTANT,
            content="Your order is on the way.",
            sources=[{"filename": "policy.pdf", "page": 1, "snippet": "Shipping takes 3 days."}],
        )
        db.add(reply)
        db.commit()

        db.refresh(conv)
        assert conv.message_count == 2
        assert conv.updated_at > old_updated_at

        # Deleting a message decrements message_count via trigger.
        db.delete(reply)
        db.commit()
        db.refresh(conv)
        assert conv.message_count == 1

        # Deleting the conversation sets question_logs.conversation_id = NULL
        # while keeping NOT NULL question_logs.company_id intact!
        db.delete(conv)
        db.commit()

        qlog = db.get(QuestionLog, ids["qlog_a_id"])
        assert qlog is not None
        assert qlog.conversation_id is None
        assert qlog.company_id == ids["comp_a_id"]


def test_rls_tenant_and_role_isolation(seeded_tenants):
    ids = seeded_tenants

    # 1. Company A admin (either admin_a1 or admin_a2) sees ALL Company A conversations,
    # messages, docs, and question_logs — and ZERO Company B rows!
    with SessionLocal() as db:
        set_rls_context(
            db,
            role=UserRole.ADMIN,
            company_id=ids["comp_a_id"],
            user_id=ids["admin_a2_id"],
        )
        convs = db.execute(select(Conversation)).scalars().all()
        msgs = db.execute(select(Message)).scalars().all()
        docs = db.execute(select(DocumentRecord)).scalars().all()
        qlogs = db.execute(select(QuestionLog)).scalars().all()

        assert {c.id for c in convs} == {ids["conv_a1_id"], ids["conv_a2_id"]}
        assert {m.company_id for m in msgs} == {ids["comp_a_id"]}
        assert len(msgs) == 2
        assert {d.id for d in docs} == {ids["doc_a_id"]}
        assert {q.id for q in qlogs} == {ids["qlog_a_id"]}
        db.rollback()

    # 2. Company A customer_1 sees ONLY their own conversation & message — NOT customer_2,
    # NOT Company B, and ZERO documents or question_logs.
    with SessionLocal() as db:
        set_rls_context(
            db,
            role=UserRole.CUSTOMER,
            company_id=ids["comp_a_id"],
            user_id=ids["cust_a1_id"],
        )
        convs = db.execute(select(Conversation)).scalars().all()
        msgs = db.execute(select(Message)).scalars().all()
        docs = db.execute(select(DocumentRecord)).scalars().all()
        qlogs = db.execute(select(QuestionLog)).scalars().all()

        assert [c.id for c in convs] == [ids["conv_a1_id"]]
        assert len(msgs) == 1 and msgs[0].conversation_id == ids["conv_a1_id"]
        assert docs == []
        assert qlogs == []
        db.rollback()

    # 3. Super Admin has NO access to tenant documents, conversations, messages, or analytics.
    with SessionLocal() as db:
        set_rls_context(
            db,
            role=UserRole.SUPER_ADMIN,
            company_id=None,
            user_id=ids["super_admin_id"],
        )
        assert db.execute(select(DocumentRecord)).scalars().all() == []
        assert db.execute(select(Conversation)).scalars().all() == []
        assert db.execute(select(Message)).scalars().all() == []
        assert db.execute(select(QuestionLog)).scalars().all() == []
        db.rollback()

    # 4. Customer cannot insert a document (RLS WITH CHECK blocks it).
    with SessionLocal() as db:
        set_rls_context(
            db,
            role=UserRole.CUSTOMER,
            company_id=ids["comp_a_id"],
            user_id=ids["cust_a1_id"],
        )
        db.add(
            DocumentRecord(
                company_id=ids["comp_a_id"],
                filename="hacked.pdf",
                file_hash="c" * 64,
                file_size_bytes=123,
            )
        )
        with pytest.raises(ProgrammingError):
            db.commit()
        db.rollback()


def test_seed_super_admin_is_idempotent():
    email = f"seed-test-{uuid.uuid4().hex[:8]}@example.com"
    try:
        user1, created1 = seed_super_admin(
            email=email,
            password="StrongPassword123!",
            full_name="Seeded Owner",
        )
        assert created1 is True
        assert user1.role == UserRole.SUPER_ADMIN
        assert user1.company_id is None

        user2, created2 = seed_super_admin(
            email=email.upper(),
            password="StrongPassword123!",
            full_name="Seeded Owner",
        )
        assert created2 is False
        assert user2.id == user1.id
    finally:
        with SessionLocal() as db:
            db.execute(delete(User).where(User.id == user1.id))
            db.commit()
