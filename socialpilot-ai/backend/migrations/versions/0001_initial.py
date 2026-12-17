"""Initial migration — all tables

Revision ID: 0001
Revises: None
Create Date: 2026-11-26
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Enable required extensions
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto")

    # --- users ---
    op.create_table(
        "users",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("email", sa.String(255), unique=True, nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("full_name", sa.String(255), nullable=False),
        sa.Column("is_platform_admin", sa.Boolean(), server_default=sa.text("false")),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true")),
        sa.Column("email_verified_at", sa.DateTime(timezone=True)),
        sa.Column("last_login_at", sa.DateTime(timezone=True)),
        sa.Column("preferred_language", sa.String(10), server_default="en"),
        sa.Column("avatar_url", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
    )
    op.create_index("ix_users_email", "users", [sa.text("lower(email)")])

    # --- refresh_tokens ---
    op.create_table(
        "refresh_tokens",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=True),
        sa.Column("token_hash", sa.String(255), unique=True, nullable=False),
        sa.Column("family_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True)),
        sa.Column("replaced_by", postgresql.UUID(as_uuid=True)),
        sa.Column("user_agent", sa.Text()),
        sa.Column("ip", sa.String(45)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
    )
    op.create_index("ix_refresh_tokens_user_id", "refresh_tokens", ["user_id"])
    op.create_index("ix_refresh_tokens_token_hash", "refresh_tokens", ["token_hash"])
    op.create_index("ix_refresh_tokens_family_id", "refresh_tokens", ["family_id"])

    # --- businesses ---
    op.create_table(
        "businesses",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("slug", sa.String(255), unique=True, nullable=False),
        sa.Column("category", sa.String(100)),
        sa.Column("description", sa.Text()),
        sa.Column("country", sa.String(10), server_default="NP"),
        sa.Column("timezone", sa.String(50), server_default="Asia/Kathmandu"),
        sa.Column("currency", sa.String(10), server_default="NPR"),
        sa.Column("phone", sa.String(30)),
        sa.Column("email", sa.String(255)),
        sa.Column("address", sa.Text()),
        sa.Column("website", sa.String(500)),
        sa.Column("logo_url", sa.Text()),
        sa.Column("business_hours", postgresql.JSONB()),
        sa.Column("status", sa.String(20), server_default="active"),
        sa.Column("onboarding_completed_at", sa.DateTime(timezone=True)),
        sa.Column("deleted_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
    )
    op.create_index("ix_businesses_slug", "businesses", ["slug"])

    # --- business_members ---
    op.create_table(
        "business_members",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("business_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=True),
        sa.Column("role", sa.String(20), nullable=False, server_default="staff"),
        sa.Column("permissions", postgresql.JSONB()),
        sa.Column("status", sa.String(20), server_default="active"),
        sa.Column("invited_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("invitation_token", sa.String(255), unique=True),
        sa.Column("invitation_email", sa.String(255)),
        sa.Column("invited_at", sa.DateTime(timezone=True)),
        sa.Column("joined_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.UniqueConstraint("business_id", "user_id", name="uq_business_member"),
    )
    op.create_index("ix_business_members_business_id", "business_members", ["business_id"])
    op.create_index("ix_business_members_user_id", "business_members", ["user_id"])

    # --- ai_runs (created before messages due to FK) ---
    op.create_table(
        "ai_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("business_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("conversation_id", postgresql.UUID(as_uuid=True)),  # FK added after conversations table
        sa.Column("message_id", postgresql.UUID(as_uuid=True)),
        sa.Column("detected_language", sa.String(10)),
        sa.Column("detected_intent", sa.String(100)),
        sa.Column("confidence", sa.Float()),
        sa.Column("retrieved_sources", postgresql.JSONB()),
        sa.Column("model", sa.String(100)),
        sa.Column("prompt_tokens", sa.Integer()),
        sa.Column("completion_tokens", sa.Integer()),
        sa.Column("cost_estimate", sa.Numeric(10, 6)),
        sa.Column("policy_decision", postgresql.JSONB()),
        sa.Column("final_action", sa.String(50)),
        sa.Column("latency_ms", sa.Integer()),
        sa.Column("error", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
    )
    op.create_index("ix_ai_runs_business_id", "ai_runs", ["business_id"])

    # --- social_accounts ---
    op.create_table(
        "social_accounts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("business_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("platform", sa.String(30), nullable=False),
        sa.Column("platform_account_id", sa.String(255), nullable=False),
        sa.Column("display_name", sa.String(255)),
        sa.Column("username", sa.String(255)),
        sa.Column("profile_picture_url", sa.Text()),
        sa.Column("access_token_encrypted", sa.Text()),
        sa.Column("refresh_token_encrypted", sa.Text()),
        sa.Column("token_expires_at", sa.DateTime(timezone=True)),
        sa.Column("scopes_granted", sa.Text()),
        sa.Column("status", sa.String(20), server_default="connected"),
        sa.Column("last_error", sa.Text()),
        sa.Column("last_synced_at", sa.DateTime(timezone=True)),
        sa.Column("capabilities", postgresql.JSONB()),
        sa.Column("metadata", postgresql.JSONB()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.UniqueConstraint("business_id", "platform", "platform_account_id", name="uq_social_account"),
    )
    op.create_index("ix_social_accounts_business_id", "social_accounts", ["business_id"])

    # --- customers ---
    op.create_table(
        "customers",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("business_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("platform", sa.String(30)),
        sa.Column("platform_user_id", sa.String(255)),
        sa.Column("display_name", sa.String(255)),
        sa.Column("profile_picture_url", sa.Text()),
        sa.Column("phone", sa.String(30)),
        sa.Column("email", sa.String(255)),
        sa.Column("notes", sa.Text()),
        sa.Column("communication_preferences", postgresql.JSONB()),
        sa.Column("first_seen_at", sa.DateTime(timezone=True)),
        sa.Column("last_interaction_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.UniqueConstraint("business_id", "platform", "platform_user_id", name="uq_customer_platform"),
    )
    op.create_index("ix_customers_business_id", "customers", ["business_id"])

    # --- conversations ---
    op.create_table(
        "conversations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("business_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("social_account_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("social_accounts.id", ondelete="SET NULL")),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("customers.id", ondelete="SET NULL")),
        sa.Column("platform_conversation_id", sa.String(255)),
        sa.Column("status", sa.String(30), server_default="new"),
        sa.Column("assigned_to", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("last_message_at", sa.DateTime(timezone=True)),
        sa.Column("last_inbound_at", sa.DateTime(timezone=True)),
        sa.Column("last_outbound_at", sa.DateTime(timezone=True)),
        sa.Column("unread_count", sa.Integer(), server_default=sa.text("0")),
        sa.Column("ai_enabled", sa.Boolean(), server_default=sa.text("true")),
        sa.Column("summary", sa.Text()),
        sa.Column("detected_language", sa.String(10)),
        sa.Column("metadata", postgresql.JSONB()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
    )
    op.create_index("ix_conversations_business_id", "conversations", ["business_id"])
    op.create_index("ix_conversations_status", "conversations", ["status"])
    op.create_index("ix_conversations_last_message_at", "conversations", ["last_message_at"])
    op.create_index("ix_conversations_social_account_id", "conversations", ["social_account_id"])
    op.create_index("ix_conversations_customer_id", "conversations", ["customer_id"])

    # Add FK from ai_runs to conversations now
    op.create_foreign_key("fk_ai_runs_conversation", "ai_runs", "conversations", ["conversation_id"], ["id"], ondelete="SET NULL")

    # --- messages ---
    op.create_table(
        "messages",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("business_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("conversation_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("direction", sa.String(10), nullable=False),
        sa.Column("sender_type", sa.String(10), nullable=False),
        sa.Column("sender_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("platform_message_id", sa.String(255)),
        sa.Column("content_type", sa.String(30), server_default="text"),
        sa.Column("body", sa.Text()),
        sa.Column("attachments", postgresql.JSONB()),
        sa.Column("delivery_status", sa.String(20), server_default="queued"),
        sa.Column("failure_reason", sa.Text()),
        sa.Column("ai_run_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("ai_runs.id", ondelete="SET NULL")),
        sa.Column("platform_timestamp", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
    )
    op.create_index("ix_messages_business_id", "messages", ["business_id"])
    op.create_index("ix_messages_conversation_id", "messages", ["conversation_id"])
    op.create_index("ix_messages_platform_message_id", "messages", ["platform_message_id"])
    op.create_index("ix_messages_created_at", "messages", ["created_at"])

    # --- products ---
    op.create_table(
        "products",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("business_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(500), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("category", sa.String(100)),
        sa.Column("sku", sa.String(100)),
        sa.Column("price", sa.Numeric(12, 2)),
        sa.Column("currency", sa.String(10), server_default="NPR"),
        sa.Column("availability_status", sa.String(20), server_default="in_stock"),
        sa.Column("stock_quantity", sa.Integer()),
        sa.Column("attributes", postgresql.JSONB()),
        sa.Column("image_urls", postgresql.JSONB()),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
    )
    op.create_index("ix_products_business_id", "products", ["business_id"])

    # --- leads ---
    op.create_table(
        "leads",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("business_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("customers.id", ondelete="SET NULL")),
        sa.Column("conversation_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("conversations.id", ondelete="SET NULL")),
        sa.Column("source", sa.String(50)),
        sa.Column("interested_product_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("products.id", ondelete="SET NULL")),
        sa.Column("interest_text", sa.Text()),
        sa.Column("purchase_intent_score", sa.Float()),
        sa.Column("status", sa.String(20), server_default="new"),
        sa.Column("assigned_to", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("follow_up_at", sa.DateTime(timezone=True)),
        sa.Column("notes", sa.Text()),
        sa.Column("converted_value", sa.Numeric(12, 2)),
        sa.Column("created_by_type", sa.String(20), server_default="human"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
    )
    op.create_index("ix_leads_business_id", "leads", ["business_id"])
    op.create_index("ix_leads_status", "leads", ["status"])

    # --- knowledge_documents ---
    op.create_table(
        "knowledge_documents",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("business_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(500), nullable=False),
        sa.Column("source_type", sa.String(30), server_default="manual"),
        sa.Column("file_path", sa.Text()),
        sa.Column("mime_type", sa.String(100)),
        sa.Column("status", sa.String(20), server_default="pending"),
        sa.Column("error", sa.Text()),
        sa.Column("version", sa.Integer(), server_default=sa.text("1")),
        sa.Column("content_hash", sa.String(64)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
    )
    op.create_index("ix_knowledge_documents_business_id", "knowledge_documents", ["business_id"])

    # --- knowledge_chunks ---
    op.create_table(
        "knowledge_chunks",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("business_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("document_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("knowledge_documents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("token_count", sa.Integer()),
        sa.Column("metadata", postgresql.JSONB()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
    )
    op.create_index("ix_knowledge_chunks_business_id", "knowledge_chunks", ["business_id"])
    op.create_index("ix_knowledge_chunks_document_id", "knowledge_chunks", ["document_id"])
    # Embedding column (vector type) — added via raw SQL
    op.execute("ALTER TABLE knowledge_chunks ADD COLUMN embedding vector(1536)")
    # HNSW index for fast approximate nearest-neighbor search
    op.execute("""
        CREATE INDEX ix_knowledge_chunks_embedding
        ON knowledge_chunks
        USING hnsw (embedding vector_cosine_ops)
        WITH (m = 16, ef_construction = 64)
    """)

    # --- ai_settings ---
    op.create_table(
        "ai_settings",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("business_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("automation_mode", sa.String(20), server_default="assisted"),
        sa.Column("brand_voice", sa.Text()),
        sa.Column("language_preferences", postgresql.JSONB()),
        sa.Column("confidence_threshold", sa.Float(), server_default=sa.text("0.7")),
        sa.Column("max_auto_messages_per_conversation", sa.Integer(), server_default=sa.text("5")),
        sa.Column("auto_reply_enabled", sa.Boolean(), server_default=sa.text("false")),
        sa.Column("paused_at", sa.DateTime(timezone=True)),
        sa.Column("paused_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("business_hours_only", sa.Boolean(), server_default=sa.text("true")),
        sa.Column("escalation_rules", postgresql.JSONB()),
        sa.Column("custom_instructions", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.UniqueConstraint("business_id", name="uq_ai_settings_business"),
    )

    # --- automation_rules ---
    op.create_table(
        "automation_rules",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("business_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("rule_type", sa.String(50)),
        sa.Column("intent", sa.String(100)),
        sa.Column("action", sa.String(30), server_default="require_approval"),
        sa.Column("conditions", postgresql.JSONB()),
        sa.Column("priority", sa.Integer(), server_default=sa.text("0")),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
    )
    op.create_index("ix_automation_rules_business_id", "automation_rules", ["business_id"])

    # --- content_posts ---
    op.create_table(
        "content_posts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("business_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("title", sa.String(500)),
        sa.Column("caption", sa.Text()),
        sa.Column("hashtags", postgresql.JSONB()),
        sa.Column("media", postgresql.JSONB()),
        sa.Column("target_platforms", postgresql.JSONB()),
        sa.Column("content_type", sa.String(30)),
        sa.Column("language", sa.String(10)),
        sa.Column("tone", sa.String(30)),
        sa.Column("objective", sa.String(100)),
        sa.Column("status", sa.String(20), server_default="draft"),
        sa.Column("approved_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("approved_at", sa.DateTime(timezone=True)),
        sa.Column("ai_generated", sa.Boolean(), server_default=sa.text("false")),
        sa.Column("generation_metadata", postgresql.JSONB()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
    )
    op.create_index("ix_content_posts_business_id", "content_posts", ["business_id"])
    op.create_index("ix_content_posts_status", "content_posts", ["status"])

    # --- scheduled_posts ---
    op.create_table(
        "scheduled_posts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("business_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("content_post_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("content_posts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("social_account_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("social_accounts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("scheduled_for", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(20), server_default="scheduled"),
        sa.Column("attempts", sa.Integer(), server_default=sa.text("0")),
        sa.Column("next_retry_at", sa.DateTime(timezone=True)),
        sa.Column("platform_post_id", sa.String(255)),
        sa.Column("published_at", sa.DateTime(timezone=True)),
        sa.Column("last_error", sa.Text()),
        sa.Column("idempotency_key", sa.String(255), unique=True, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
    )
    op.create_index("ix_scheduled_posts_business_id", "scheduled_posts", ["business_id"])
    op.create_index("ix_scheduled_posts_scheduled_for", "scheduled_posts", ["scheduled_for"])
    op.create_index("ix_scheduled_posts_status", "scheduled_posts", ["status"])

    # --- subscription_plans ---
    op.create_table(
        "subscription_plans",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("code", sa.String(50), unique=True, nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("price_amount", sa.Numeric(10, 2), nullable=False),
        sa.Column("currency", sa.String(10), server_default="NPR"),
        sa.Column("billing_interval", sa.String(20), server_default="monthly"),
        sa.Column("entitlements", postgresql.JSONB(), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true")),
        sa.Column("sort_order", sa.Integer(), server_default=sa.text("0")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
    )

    # --- subscriptions ---
    op.create_table(
        "subscriptions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("business_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("plan_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("subscription_plans.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("status", sa.String(20), server_default="trialing"),
        sa.Column("current_period_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("current_period_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("cancel_at_period_end", sa.Boolean(), server_default=sa.text("false")),
        sa.Column("payment_provider", sa.String(30)),
        sa.Column("provider_customer_id", sa.String(255)),
        sa.Column("provider_subscription_id", sa.String(255)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
    )
    op.create_index("ix_subscriptions_business_id", "subscriptions", ["business_id"])
    op.create_index("ix_subscriptions_status", "subscriptions", ["status"])

    # --- usage_records ---
    op.create_table(
        "usage_records",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("business_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("metric", sa.String(50), nullable=False),
        sa.Column("period_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("period_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("count", sa.Integer(), server_default=sa.text("0")),
        sa.Column("limit_value", sa.Integer()),
        sa.Column("last_recorded_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.UniqueConstraint("business_id", "metric", "period_start", name="uq_usage_record"),
    )
    op.create_index("ix_usage_records_business_id", "usage_records", ["business_id"])

    # --- audit_logs ---
    op.create_table(
        "audit_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("business_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("businesses.id", ondelete="SET NULL")),
        sa.Column("actor_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("actor_type", sa.String(20), server_default="user"),
        sa.Column("action", sa.String(100), nullable=False),
        sa.Column("entity_type", sa.String(50)),
        sa.Column("entity_id", sa.String(255)),
        sa.Column("metadata", postgresql.JSONB()),
        sa.Column("ip", sa.String(45)),
        sa.Column("user_agent", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
    )
    op.create_index("ix_audit_logs_business_id", "audit_logs", ["business_id"])
    op.create_index("ix_audit_logs_action", "audit_logs", ["action"])
    op.create_index("ix_audit_logs_created_at", "audit_logs", ["created_at"])

    # --- webhook_events ---
    op.create_table(
        "webhook_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("provider", sa.String(30), nullable=False),
        sa.Column("event_id", sa.String(255), nullable=False),
        sa.Column("event_type", sa.String(100)),
        sa.Column("business_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("businesses.id", ondelete="SET NULL")),
        sa.Column("payload", postgresql.JSONB()),
        sa.Column("signature_valid", sa.Boolean()),
        sa.Column("status", sa.String(20), server_default="received"),
        sa.Column("attempts", sa.Integer(), server_default=sa.text("0")),
        sa.Column("error", sa.Text()),
        sa.Column("received_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.Column("processed_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("provider", "event_id", name="uq_webhook_event"),
    )
    op.create_index("ix_webhook_events_business_id", "webhook_events", ["business_id"])

    # ========================================================================
    # Row Level Security policies (defense in depth)
    # ========================================================================
    business_owned_tables = [
        "social_accounts", "customers", "conversations", "messages",
        "ai_runs", "ai_settings", "automation_rules",
        "knowledge_documents", "knowledge_chunks",
        "content_posts", "scheduled_posts", "products", "leads",
        "subscriptions", "usage_records",
    ]

    for table in business_owned_tables:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"""
            CREATE POLICY tenant_isolation_{table} ON {table}
            USING (
                current_setting('app.bypass_rls', true) = 'on'
                OR business_id::text = current_setting('app.current_business_id', true)
            )
            WITH CHECK (
                current_setting('app.bypass_rls', true) = 'on'
                OR business_id::text = current_setting('app.current_business_id', true)
            )
        """)
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")

    # Allow owners to read subscriptions across their own businesses (for max_workspaces check)
    op.execute("""
        CREATE POLICY owner_read_subscriptions ON subscriptions
        FOR SELECT
        USING (
            EXISTS (
                SELECT 1 FROM business_members bm
                WHERE bm.business_id = subscriptions.business_id
                AND bm.user_id::text = current_setting('app.current_user_id', true)
                AND bm.role = 'owner'
                AND bm.status = 'active'
            )
        )
    """)

    # RLS for business_members (scoped by active business, own user memberships, or invite token)
    op.execute("ALTER TABLE business_members ENABLE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY tenant_isolation_business_members ON business_members
        USING (
            current_setting('app.bypass_rls', true) = 'on'
            OR business_id::text = current_setting('app.current_business_id', true)
            OR user_id::text = current_setting('app.current_user_id', true)
            OR (
                invitation_token IS NOT NULL
                AND invitation_token = current_setting('app.invitation_token', true)
            )
        )
        WITH CHECK (
            current_setting('app.bypass_rls', true) = 'on'
            OR business_id::text = current_setting('app.current_business_id', true)
            OR (
                invitation_token IS NOT NULL
                AND invitation_token = current_setting('app.invitation_token', true)
            )
        )
    """)
    op.execute("ALTER TABLE business_members FORCE ROW LEVEL SECURITY")

    # audit_logs and webhook_events have nullable business_id
    for table in ["audit_logs", "webhook_events"]:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"""
            CREATE POLICY tenant_isolation_{table} ON {table}
            USING (
                current_setting('app.bypass_rls', true) = 'on'
                OR business_id IS NULL
                OR business_id::text = current_setting('app.current_business_id', true)
            )
            WITH CHECK (
                current_setting('app.bypass_rls', true) = 'on'
                OR business_id IS NULL
                OR business_id::text = current_setting('app.current_business_id', true)
            )
        """)
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")


def downgrade() -> None:
    # Drop all tables in reverse order
    tables = [
        "webhook_events", "audit_logs", "usage_records", "subscriptions",
        "subscription_plans", "scheduled_posts", "content_posts",
        "automation_rules", "ai_settings", "knowledge_chunks",
        "knowledge_documents", "leads", "products", "messages",
        "conversations", "customers", "social_accounts", "ai_runs",
        "business_members", "businesses", "refresh_tokens", "users",
    ]
    for table in tables:
        op.drop_table(table)
    op.execute("DROP EXTENSION IF EXISTS vector")
    op.execute("DROP EXTENSION IF EXISTS pgcrypto")
