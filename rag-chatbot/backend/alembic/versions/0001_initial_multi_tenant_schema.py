"""Initial multi-tenant PostgreSQL schema with composite FKs, triggers, and RLS.

Revision ID: 0001_multi_tenant_init
Revises:
Create Date: 2026-12-07
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0001_multi_tenant_init"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto;")

    # Non-superuser role for transaction-local RLS enforcement (`SET LOCAL ROLE rag_app`).
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'rag_app') THEN
                CREATE ROLE rag_app NOLOGIN NOSUPERUSER NOBYPASSRLS;
            END IF;
        END
        $$;
        """
    )

    # ------------------------------------------------------------------ tables
    op.create_table(
        "companies",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("slug", sa.String(length=80), nullable=False),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("logo_url", sa.Text(), nullable=True),
        sa.Column("welcome_message", sa.Text(), nullable=True),
        sa.Column("primary_color", sa.String(length=7), nullable=True),
        sa.Column(
            "settings",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "is_active",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.UniqueConstraint("slug", name="uq_companies_slug"),
        sa.CheckConstraint(
            "slug ~ '^[a-z0-9]+(?:-[a-z0-9]+)*$'",
            name="ck_companies_slug_format",
        ),
    )

    op.create_table(
        "users",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("company_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("full_name", sa.String(length=120), nullable=False),
        sa.Column("role", sa.String(length=20), nullable=False),
        sa.Column(
            "is_active",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(
            ["company_id"],
            ["companies.id"],
            name="fk_users_company_id_companies",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name="fk_users_created_by_users",
            ondelete="SET NULL",
        ),
        sa.CheckConstraint(
            "role IN ('super_admin', 'admin', 'customer')",
            name="ck_users_role_valid",
        ),
        sa.CheckConstraint(
            "(role = 'super_admin' AND company_id IS NULL) OR "
            "(role IN ('admin', 'customer') AND company_id IS NOT NULL)",
            name="ck_users_role_company_consistency",
        ),
        sa.UniqueConstraint("id", "company_id", name="uq_users_id_company_id"),
    )

    # Deferred FK for companies.created_by -> users.id (breaks circular DDL dependency).
    op.create_foreign_key(
        "fk_companies_created_by_users",
        "companies",
        "users",
        ["created_by"],
        ["id"],
        ondelete="SET NULL",
    )

    op.create_table(
        "refresh_tokens",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("user_agent", sa.Text(), nullable=True),
        sa.Column("ip_address", postgresql.INET(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_refresh_tokens_user_id_users",
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint("token_hash", name="uq_refresh_tokens_token_hash"),
    )

    op.create_table(
        "documents",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("company_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("uploaded_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("filename", sa.String(length=255), nullable=False),
        sa.Column("file_hash", sa.String(length=64), nullable=False),
        sa.Column("mime_type", sa.String(length=100), nullable=True),
        sa.Column("file_size_bytes", sa.BigInteger(), nullable=False),
        sa.Column(
            "chunk_count",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column("page_count", sa.Integer(), nullable=True),
        sa.Column(
            "status",
            sa.String(length=20),
            nullable=False,
            server_default=sa.text("'processing'"),
        ),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(
            ["company_id"],
            ["companies.id"],
            name="fk_documents_company_id_companies",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["uploaded_by"],
            ["users.id"],
            name="fk_documents_uploaded_by_users",
            ondelete="SET NULL",
        ),
        sa.UniqueConstraint("company_id", "filename", name="uq_documents_company_filename"),
        sa.CheckConstraint("file_size_bytes > 0", name="ck_documents_file_size_positive"),
        sa.CheckConstraint("chunk_count >= 0", name="ck_documents_chunk_count_non_negative"),
        sa.CheckConstraint(
            "page_count IS NULL OR page_count >= 1",
            name="ck_documents_page_count_positive",
        ),
        sa.CheckConstraint(
            "status IN ('processing', 'indexed', 'failed')",
            name="ck_documents_status_valid",
        ),
    )

    op.create_table(
        "conversations",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("company_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "title",
            sa.String(length=120),
            nullable=False,
            server_default=sa.text("'New Chat'"),
        ),
        sa.Column(
            "message_count",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "is_archived",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(
            ["company_id"],
            ["companies.id"],
            name="fk_conversations_company_id_companies",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "company_id"],
            ["users.id", "users.company_id"],
            name="fk_conversations_user_company",
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint("id", "company_id", name="uq_conversations_id_company_id"),
        sa.CheckConstraint(
            "message_count >= 0",
            name="ck_conversations_message_count_non_negative",
        ),
    )

    op.create_table(
        "messages",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("conversation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("company_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("role", sa.String(length=16), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column(
            "sources",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("feedback", sa.String(length=8), nullable=True),
        sa.Column("response_ms", sa.Float(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(
            ["company_id"],
            ["companies.id"],
            name="fk_messages_company_id_companies",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["conversation_id", "company_id"],
            ["conversations.id", "conversations.company_id"],
            name="fk_messages_conversation_company",
            ondelete="CASCADE",
        ),
        sa.CheckConstraint("role IN ('user', 'assistant')", name="ck_messages_role_valid"),
        sa.CheckConstraint(
            "feedback IS NULL OR feedback IN ('up', 'down')",
            name="ck_messages_feedback_valid",
        ),
    )

    op.create_table(
        "question_logs",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("company_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("conversation_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("message_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "asked_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column(
            "answered",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column(
            "source_count",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "sources",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("response_ms", sa.Float(), nullable=True),
        sa.Column(
            "failed",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column(
            "is_demo",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column("embedding", sa.LargeBinary(), nullable=True),
        sa.ForeignKeyConstraint(
            ["company_id"],
            ["companies.id"],
            name="fk_question_logs_company_id_companies",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_question_logs_user_id_users",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["message_id"],
            ["messages.id"],
            name="fk_question_logs_message_id_messages",
            ondelete="SET NULL",
        ),
        sa.CheckConstraint(
            "source_count >= 0",
            name="ck_question_logs_source_count_non_negative",
        ),
    )

    # PostgreSQL 15+ column-scoped ON DELETE SET NULL preserves NOT NULL company_id
    # while still guaranteeing conversation_id belongs to the same company.
    op.execute(
        """
        ALTER TABLE question_logs
        ADD CONSTRAINT fk_question_logs_conversation_company
        FOREIGN KEY (conversation_id, company_id)
        REFERENCES conversations (id, company_id)
        ON DELETE SET NULL (conversation_id);
        """
    )

    # ------------------------------------------------------------------ indexes
    op.execute(
        """
        CREATE UNIQUE INDEX uq_users_company_email
            ON users (company_id, lower(email))
            WHERE company_id IS NOT NULL;
        """
    )
    op.execute(
        """
        CREATE UNIQUE INDEX uq_users_superadmin_email
            ON users (lower(email))
            WHERE company_id IS NULL;
        """
    )
    op.execute(
        """
        CREATE INDEX idx_users_company_role
            ON users (company_id, role)
            WHERE company_id IS NOT NULL;
        """
    )

    op.create_index(
        "idx_refresh_tokens_user_revoked",
        "refresh_tokens",
        ["user_id", "revoked_at"],
    )
    op.create_index("idx_refresh_tokens_expires_at", "refresh_tokens", ["expires_at"])

    op.execute(
        """
        CREATE INDEX idx_documents_company_created_at
            ON documents (company_id, created_at DESC);
        """
    )
    op.create_index(
        "idx_documents_company_file_hash",
        "documents",
        ["company_id", "file_hash"],
    )

    op.execute(
        """
        CREATE INDEX idx_conversations_admin_browse
            ON conversations (company_id, updated_at DESC);
        """
    )
    op.execute(
        """
        CREATE INDEX idx_conversations_customer_sidebar
            ON conversations (company_id, user_id, updated_at DESC)
            WHERE is_archived = FALSE;
        """
    )

    op.execute(
        """
        CREATE INDEX idx_messages_conversation_time
            ON messages (conversation_id, created_at ASC);
        """
    )
    op.execute(
        """
        CREATE INDEX idx_messages_company_created_at
            ON messages (company_id, created_at DESC);
        """
    )

    op.execute(
        """
        CREATE INDEX idx_qlogs_company_asked_at
            ON question_logs (company_id, asked_at DESC);
        """
    )
    op.execute(
        """
        CREATE INDEX idx_qlogs_missing_embedding
            ON question_logs (company_id, id)
            WHERE embedding IS NULL;
        """
    )
    op.execute(
        """
        CREATE INDEX idx_qlogs_unanswered
            ON question_logs (company_id, asked_at DESC)
            WHERE answered = FALSE AND failed = FALSE;
        """
    )
    op.execute(
        """
        CREATE INDEX idx_qlogs_sources_gin
            ON question_logs USING GIN (sources);
        """
    )

    # ------------------------------------------------------------------ triggers
    op.execute(
        """
        CREATE OR REPLACE FUNCTION set_updated_at()
        RETURNS TRIGGER AS $$
        BEGIN
            NEW.updated_at = NOW();
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
        """
    )

    for table in ("companies", "users", "documents", "conversations"):
        op.execute(
            f"""
            CREATE TRIGGER trg_{table}_set_updated_at
            BEFORE UPDATE ON {table}
            FOR EACH ROW
            EXECUTE FUNCTION set_updated_at();
            """
        )

    op.execute(
        """
        CREATE OR REPLACE FUNCTION on_message_inserted()
        RETURNS TRIGGER AS $$
        BEGIN
            UPDATE conversations
               SET message_count = message_count + 1,
                   updated_at = NOW()
             WHERE id = NEW.conversation_id
               AND company_id = NEW.company_id;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_messages_after_insert
        AFTER INSERT ON messages
        FOR EACH ROW
        EXECUTE FUNCTION on_message_inserted();
        """
    )

    op.execute(
        """
        CREATE OR REPLACE FUNCTION on_message_deleted()
        RETURNS TRIGGER AS $$
        BEGIN
            UPDATE conversations
               SET message_count = GREATEST(message_count - 1, 0)
             WHERE id = OLD.conversation_id
               AND company_id = OLD.company_id;
            RETURN OLD;
        END;
        $$ LANGUAGE plpgsql;
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_messages_after_delete
        AFTER DELETE ON messages
        FOR EACH ROW
        EXECUTE FUNCTION on_message_deleted();
        """
    )

    # ------------------------------------------------------------------ RLS
    op.execute(
        """
        CREATE OR REPLACE FUNCTION app_current_uuid(setting_name TEXT)
        RETURNS UUID AS $$
        SELECT NULLIF(current_setting(setting_name, true), '')::uuid;
        $$ LANGUAGE sql STABLE;
        """
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION app_current_role()
        RETURNS TEXT AS $$
        SELECT COALESCE(current_setting('app.current_role', true), '');
        $$ LANGUAGE sql STABLE;
        """
    )

    # documents: strictly company admins only (super_admin & customers see 0 rows).
    op.execute("ALTER TABLE documents ENABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE documents FORCE ROW LEVEL SECURITY;")
    op.execute(
        """
        CREATE POLICY documents_admin_tenant_policy ON documents
        FOR ALL
        TO rag_app
        USING (
            app_current_role() = 'admin'
            AND company_id = app_current_uuid('app.current_company_id')
        )
        WITH CHECK (
            app_current_role() = 'admin'
            AND company_id = app_current_uuid('app.current_company_id')
        );
        """
    )

    # conversations: company admins can read all company conversations;
    # customers can read/write only their own conversations within their company.
    op.execute("ALTER TABLE conversations ENABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE conversations FORCE ROW LEVEL SECURITY;")
    op.execute(
        """
        CREATE POLICY conversations_select_policy ON conversations
        FOR SELECT
        TO rag_app
        USING (
            company_id = app_current_uuid('app.current_company_id')
            AND (
                app_current_role() = 'admin'
                OR (
                    app_current_role() = 'customer'
                    AND user_id = app_current_uuid('app.current_user_id')
                )
            )
        );
        """
    )
    op.execute(
        """
        CREATE POLICY conversations_customer_write_policy ON conversations
        FOR INSERT
        TO rag_app
        WITH CHECK (
            app_current_role() = 'customer'
            AND company_id = app_current_uuid('app.current_company_id')
            AND user_id = app_current_uuid('app.current_user_id')
        );
        """
    )
    op.execute(
        """
        CREATE POLICY conversations_customer_update_policy ON conversations
        FOR UPDATE
        TO rag_app
        USING (
            app_current_role() = 'customer'
            AND company_id = app_current_uuid('app.current_company_id')
            AND user_id = app_current_uuid('app.current_user_id')
        )
        WITH CHECK (
            app_current_role() = 'customer'
            AND company_id = app_current_uuid('app.current_company_id')
            AND user_id = app_current_uuid('app.current_user_id')
        );
        """
    )
    op.execute(
        """
        CREATE POLICY conversations_customer_delete_policy ON conversations
        FOR DELETE
        TO rag_app
        USING (
            app_current_role() = 'customer'
            AND company_id = app_current_uuid('app.current_company_id')
            AND user_id = app_current_uuid('app.current_user_id')
        );
        """
    )

    # messages: company admins read all messages in their company;
    # customers read/write messages belonging to their own conversations.
    op.execute("ALTER TABLE messages ENABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE messages FORCE ROW LEVEL SECURITY;")
    op.execute(
        """
        CREATE POLICY messages_select_policy ON messages
        FOR SELECT
        TO rag_app
        USING (
            company_id = app_current_uuid('app.current_company_id')
            AND (
                app_current_role() = 'admin'
                OR (
                    app_current_role() = 'customer'
                    AND EXISTS (
                        SELECT 1 FROM conversations c
                         WHERE c.id = messages.conversation_id
                           AND c.company_id = messages.company_id
                           AND c.user_id = app_current_uuid('app.current_user_id')
                    )
                )
            )
        );
        """
    )
    op.execute(
        """
        CREATE POLICY messages_customer_write_policy ON messages
        FOR INSERT
        TO rag_app
        WITH CHECK (
            app_current_role() = 'customer'
            AND company_id = app_current_uuid('app.current_company_id')
            AND EXISTS (
                SELECT 1 FROM conversations c
                 WHERE c.id = messages.conversation_id
                   AND c.company_id = messages.company_id
                   AND c.user_id = app_current_uuid('app.current_user_id')
            )
        );
        """
    )
    op.execute(
        """
        CREATE POLICY messages_customer_update_policy ON messages
        FOR UPDATE
        TO rag_app
        USING (
            app_current_role() = 'customer'
            AND company_id = app_current_uuid('app.current_company_id')
            AND EXISTS (
                SELECT 1 FROM conversations c
                 WHERE c.id = messages.conversation_id
                   AND c.company_id = messages.company_id
                   AND c.user_id = app_current_uuid('app.current_user_id')
            )
        )
        WITH CHECK (
            app_current_role() = 'customer'
            AND company_id = app_current_uuid('app.current_company_id')
        );
        """
    )

    # question_logs: company admins read/update/delete their own company logs;
    # customers & admins can insert logs for their own company.
    op.execute("ALTER TABLE question_logs ENABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE question_logs FORCE ROW LEVEL SECURITY;")
    op.execute(
        """
        CREATE POLICY question_logs_admin_read_policy ON question_logs
        FOR SELECT
        TO rag_app
        USING (
            app_current_role() = 'admin'
            AND company_id = app_current_uuid('app.current_company_id')
        );
        """
    )
    op.execute(
        """
        CREATE POLICY question_logs_insert_policy ON question_logs
        FOR INSERT
        TO rag_app
        WITH CHECK (
            app_current_role() IN ('admin', 'customer')
            AND company_id = app_current_uuid('app.current_company_id')
        );
        """
    )
    op.execute(
        """
        CREATE POLICY question_logs_admin_update_policy ON question_logs
        FOR UPDATE
        TO rag_app
        USING (
            app_current_role() = 'admin'
            AND company_id = app_current_uuid('app.current_company_id')
        )
        WITH CHECK (
            app_current_role() = 'admin'
            AND company_id = app_current_uuid('app.current_company_id')
        );
        """
    )
    op.execute(
        """
        CREATE POLICY question_logs_admin_delete_policy ON question_logs
        FOR DELETE
        TO rag_app
        USING (
            app_current_role() = 'admin'
            AND company_id = app_current_uuid('app.current_company_id')
        );
        """
    )

    # Grant least-privilege table & sequence access to rag_app.
    op.execute("GRANT USAGE ON SCHEMA public TO rag_app;")
    op.execute(
        "GRANT SELECT, INSERT, UPDATE, DELETE ON "
        "companies, users, refresh_tokens, documents, conversations, messages, question_logs "
        "TO rag_app;"
    )
    op.execute("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO rag_app;")


def downgrade() -> None:
    op.execute("REVOKE ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public FROM rag_app;")
    op.execute(
        "REVOKE ALL PRIVILEGES ON "
        "companies, users, refresh_tokens, documents, conversations, messages, question_logs "
        "FROM rag_app;"
    )

    op.drop_table("question_logs")
    op.drop_table("messages")
    op.drop_table("conversations")
    op.drop_table("documents")
    op.drop_table("refresh_tokens")

    op.drop_constraint("fk_companies_created_by_users", "companies", type_="foreignkey")
    op.drop_table("users")
    op.drop_table("companies")

    op.execute("DROP FUNCTION IF EXISTS app_current_role();")
    op.execute("DROP FUNCTION IF EXISTS app_current_uuid(TEXT);")
    op.execute("DROP FUNCTION IF EXISTS on_message_deleted();")
    op.execute("DROP FUNCTION IF EXISTS on_message_inserted();")
    op.execute("DROP FUNCTION IF EXISTS set_updated_at();")
