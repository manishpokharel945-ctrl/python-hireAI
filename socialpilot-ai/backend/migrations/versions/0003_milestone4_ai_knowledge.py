"""Milestone 4: AI engine, knowledge base, structured policies, and platform alerts.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-06
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0003"
down_revision: Union[str, None] = "0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Conversations AI status flags
    op.add_column(
        "conversations",
        sa.Column("ai_unavailable_flag", sa.Boolean(), server_default=sa.text("false")),
    )
    op.add_column(
        "conversations",
        sa.Column("ai_status_note", sa.String(255), nullable=True),
    )
    op.add_column(
        "conversations",
        sa.Column("consecutive_ai_replies", sa.Integer(), server_default=sa.text("0")),
    )

    # Messages detected_language
    op.add_column(
        "messages",
        sa.Column("detected_language", sa.String(10), nullable=True),
    )

    # Knowledge documents metadata
    op.add_column(
        "knowledge_documents",
        sa.Column("embedding_model", sa.String(100), nullable=True),
    )
    op.add_column(
        "knowledge_documents",
        sa.Column("embedding_dimension", sa.Integer(), nullable=True),
    )
    op.add_column(
        "knowledge_documents",
        sa.Column("raw_text", sa.Text(), nullable=True),
    )

    # Trigram indexes on knowledge_chunks & products for hybrid retrieval (EN + Devanagari)
    op.execute("""
        CREATE INDEX ix_knowledge_chunks_content_trgm
        ON knowledge_chunks USING gin (content gin_trgm_ops)
    """)
    op.execute("""
        CREATE INDEX ix_products_name_trgm
        ON products USING gin (name gin_trgm_ops)
    """)

    # AI runs extended columns + idempotency unique index per message
    op.add_column("ai_runs", sa.Column("detected_urgency", sa.String(20), nullable=True))
    op.add_column("ai_runs", sa.Column("purchase_intent_score", sa.Float(), nullable=True))
    op.add_column("ai_runs", sa.Column("sensitive_flags", postgresql.JSONB(), nullable=True))
    op.add_column("ai_runs", sa.Column("prompt_version", sa.String(64), nullable=True))
    op.add_column("ai_runs", sa.Column("draft_reply", sa.Text(), nullable=True))
    op.add_column("ai_runs", sa.Column("grounding_passed", sa.Boolean(), nullable=True))
    op.add_column("ai_runs", sa.Column("grounding_errors", postgresql.JSONB(), nullable=True))
    op.add_column(
        "ai_runs",
        sa.Column("prompt_injection_detected", sa.Boolean(), server_default=sa.text("false")),
    )
    op.add_column(
        "ai_runs",
        sa.Column("approval_status", sa.String(30), server_default="none"),
    )
    op.create_index("ix_ai_runs_approval_status", "ai_runs", ["approval_status"])
    op.add_column(
        "ai_runs",
        sa.Column("reviewed_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")),
    )
    op.add_column("ai_runs", sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("ai_runs", sa.Column("rejection_reason", sa.Text(), nullable=True))
    op.execute("""
        CREATE UNIQUE INDEX uq_ai_runs_business_message
        ON ai_runs (business_id, message_id)
        WHERE message_id IS NOT NULL
    """)

    # AI settings extended columns
    op.add_column("ai_settings", sa.Column("brand_voice_examples", postgresql.JSONB(), nullable=True))
    op.add_column(
        "ai_settings",
        sa.Column("max_consecutive_auto_replies", sa.Integer(), server_default=sa.text("3")),
    )
    op.add_column("ai_settings", sa.Column("out_of_hours_template", sa.Text(), nullable=True))
    op.add_column("ai_settings", sa.Column("handoff_message_template", sa.Text(), nullable=True))
    op.add_column("ai_settings", sa.Column("permitted_intents", postgresql.JSONB(), nullable=True))
    op.add_column("ai_settings", sa.Column("restricted_intents", postgresql.JSONB(), nullable=True))

    # Structured business_policies table
    op.create_table(
        "business_policies",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("business_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("delivery_policy", sa.Text(), nullable=True),
        sa.Column("delivery_charges", postgresql.JSONB(), nullable=True),
        sa.Column("return_policy", sa.Text(), nullable=True),
        sa.Column("payment_methods", postgresql.JSONB(), nullable=True),
        sa.Column("contact_info", postgresql.JSONB(), nullable=True),
        sa.Column("hours_exceptions", postgresql.JSONB(), nullable=True),
        sa.Column("discount_rules", postgresql.JSONB(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.UniqueConstraint("business_id", name="uq_business_policies_business"),
    )
    op.create_index("ix_business_policies_business_id", "business_policies", ["business_id"])
    op.execute("ALTER TABLE business_policies ENABLE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY tenant_isolation_business_policies ON business_policies
        USING (
            current_setting('app.bypass_rls', true) = 'on'
            OR business_id::text = current_setting('app.current_business_id', true)
        )
        WITH CHECK (
            current_setting('app.bypass_rls', true) = 'on'
            OR business_id::text = current_setting('app.current_business_id', true)
        )
    """)
    op.execute("ALTER TABLE business_policies FORCE ROW LEVEL SECURITY")

    # Platform alerts table (provider outages, system warnings)
    op.create_table(
        "platform_alerts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("business_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("businesses.id", ondelete="SET NULL"), nullable=True),
        sa.Column("alert_type", sa.String(100), nullable=False),
        sa.Column("severity", sa.String(20), server_default="warning"),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("metadata", postgresql.JSONB(), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
    )
    op.create_index("ix_platform_alerts_business_id", "platform_alerts", ["business_id"])
    op.create_index("ix_platform_alerts_alert_type", "platform_alerts", ["alert_type"])
    op.create_index("ix_platform_alerts_created_at", "platform_alerts", ["created_at"])


def downgrade() -> None:
    op.drop_table("platform_alerts")
    op.drop_table("business_policies")
    for col in [
        "restricted_intents", "permitted_intents", "handoff_message_template",
        "out_of_hours_template", "max_consecutive_auto_replies", "brand_voice_examples",
    ]:
        op.drop_column("ai_settings", col)
    op.execute("DROP INDEX IF EXISTS uq_ai_runs_business_message")
    op.drop_index("ix_ai_runs_approval_status", table_name="ai_runs")
    for col in [
        "rejection_reason", "reviewed_at", "reviewed_by", "approval_status",
        "prompt_injection_detected", "grounding_errors", "grounding_passed",
        "draft_reply", "prompt_version", "sensitive_flags", "purchase_intent_score",
        "detected_urgency",
    ]:
        op.drop_column("ai_runs", col)
    op.execute("DROP INDEX IF EXISTS ix_products_name_trgm")
    op.execute("DROP INDEX IF EXISTS ix_knowledge_chunks_content_trgm")
    for col in ["raw_text", "embedding_dimension", "embedding_model"]:
        op.drop_column("knowledge_documents", col)
    op.drop_column("messages", "detected_language")
    for col in ["consecutive_ai_replies", "ai_status_note", "ai_unavailable_flag"]:
        op.drop_column("conversations", col)
