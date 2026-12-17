"""Part 2: social integrations, webhooks idempotency, messaging window, trigram search.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-04
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0002"
down_revision: Union[str, None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Trigram search extension for Nepali (Devanagari) & English full-text matching
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")

    # Enforce cross-business uniqueness for connected/non-disconnected social accounts
    op.execute("""
        CREATE UNIQUE INDEX uq_active_social_account_platform
        ON social_accounts (platform, platform_account_id)
        WHERE status != 'disconnected'
    """)

    # Conversation messaging window columns
    op.add_column(
        "conversations",
        sa.Column("messaging_window_expires_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "conversations",
        sa.Column("messaging_window_type", sa.String(30), server_default="standard_24h"),
    )

    # Message social_account_id + client_idempotency_key + DB-level deduplication constraints
    op.add_column(
        "messages",
        sa.Column(
            "social_account_id",
            sa.UUID(),
            sa.ForeignKey("social_accounts.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.create_index("ix_messages_social_account_id", "messages", ["social_account_id"])
    op.add_column(
        "messages",
        sa.Column("client_idempotency_key", sa.String(128), nullable=True),
    )
    op.execute("""
        CREATE UNIQUE INDEX uq_messages_account_platform_msg_id
        ON messages (social_account_id, platform_message_id)
        WHERE social_account_id IS NOT NULL AND platform_message_id IS NOT NULL
    """)
    op.execute("""
        CREATE UNIQUE INDEX uq_messages_conv_client_idem
        ON messages (conversation_id, client_idempotency_key)
        WHERE client_idempotency_key IS NOT NULL
    """)

    # Trigram GIN indexes for customer name and message body search (English + Devanagari)
    op.execute("""
        CREATE INDEX ix_customers_display_name_trgm
        ON customers USING gin (display_name gin_trgm_ops)
    """)
    op.execute("""
        CREATE INDEX ix_messages_body_trgm
        ON messages USING gin (body gin_trgm_ops)
    """)

    # Meta User Data Deletion Request tracking table
    op.create_table(
        "data_deletion_requests",
        sa.Column("id", sa.UUID(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("provider", sa.String(30), nullable=False),
        sa.Column("platform_user_id", sa.String(255), nullable=False),
        sa.Column("confirmation_code", sa.String(128), unique=True, nullable=False),
        sa.Column("status", sa.String(30), server_default="completed"),
        sa.Column("requested_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("data_deletion_requests")
    op.execute("DROP INDEX IF EXISTS ix_messages_body_trgm")
    op.execute("DROP INDEX IF EXISTS ix_customers_display_name_trgm")
    op.execute("DROP INDEX IF EXISTS uq_messages_conv_client_idem")
    op.execute("DROP INDEX IF EXISTS uq_messages_account_platform_msg_id")
    op.drop_column("messages", "client_idempotency_key")
    op.drop_index("ix_messages_social_account_id", table_name="messages")
    op.drop_column("messages", "social_account_id")
    op.drop_column("conversations", "messaging_window_type")
    op.drop_column("conversations", "messaging_window_expires_at")
    op.execute("DROP INDEX IF EXISTS uq_active_social_account_platform")
