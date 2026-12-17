"""Milestone 6: CRM, analytics snapshots, and usage governance.

Revision ID: 0004
Revises: 0003
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "0004"
down_revision: Union[str, None] = "0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("leads", sa.Column("lost_reason", sa.String(50), nullable=True))
    op.add_column("leads", sa.Column("ai_confidence", sa.Float(), nullable=True))
    op.add_column("leads", sa.Column("trigger_message_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("leads", sa.Column("dismissed_at", sa.DateTime(timezone=True), nullable=True))

    op.create_table(
        "customer_notes",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("business_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("customers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("author_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
    )
    op.create_index("ix_customer_notes_business_id", "customer_notes", ["business_id"])
    op.create_index("ix_customer_notes_customer_id", "customer_notes", ["customer_id"])
    op.execute("ALTER TABLE customer_notes ENABLE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY tenant_isolation_customer_notes ON customer_notes
        USING (
            current_setting('app.bypass_rls', true) = 'on'
            OR business_id::text = current_setting('app.current_business_id', true)
        )
        WITH CHECK (
            current_setting('app.bypass_rls', true) = 'on'
            OR business_id::text = current_setting('app.current_business_id', true)
        )
    """)
    op.execute("ALTER TABLE customer_notes FORCE ROW LEVEL SECURITY")

    op.create_table(
        "account_insights_daily",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("business_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("social_account_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("social_accounts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("metric_name", sa.String(100), nullable=False),
        sa.Column("metric_value", sa.Float(), nullable=False),
        sa.Column("period", sa.String(20), server_default="day"),
        sa.Column("metric_date", sa.DateTime(timezone=True), nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.Column("raw_payload", postgresql.JSONB(), nullable=True),
    )
    op.create_index("ix_account_insights_daily_business_id", "account_insights_daily", ["business_id"])
    op.create_index("ix_account_insights_daily_social_account_id", "account_insights_daily", ["social_account_id"])
    op.create_index("ix_account_insights_daily_metric_date", "account_insights_daily", ["metric_date"])

    op.create_table(
        "post_insights",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("business_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("scheduled_post_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("scheduled_posts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("social_account_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("social_accounts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("metric_name", sa.String(100), nullable=False),
        sa.Column("metric_value", sa.Float(), nullable=False),
        sa.Column("period", sa.String(20), server_default="lifetime"),
        sa.Column("fetched_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.Column("raw_payload", postgresql.JSONB(), nullable=True),
    )
    op.create_index("ix_post_insights_business_id", "post_insights", ["business_id"])
    op.create_index("ix_post_insights_scheduled_post_id", "post_insights", ["scheduled_post_id"])

    op.create_table(
        "analytics_daily",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("business_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("metric_date", sa.DateTime(timezone=True), nullable=False),
        sa.Column("metric_name", sa.String(100), nullable=False),
        sa.Column("metric_value", sa.Float(), nullable=False),
        sa.Column("dimensions", postgresql.JSONB(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
    )
    op.create_index("ix_analytics_daily_business_id", "analytics_daily", ["business_id"])
    op.create_index("ix_analytics_daily_metric_date", "analytics_daily", ["metric_date"])

    for table in ("account_insights_daily", "post_insights", "analytics_daily"):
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


def downgrade() -> None:
    for table in ("analytics_daily", "post_insights", "account_insights_daily", "customer_notes"):
        op.drop_table(table)
    op.drop_column("leads", "dismissed_at")
    op.drop_column("leads", "trigger_message_id")
    op.drop_column("leads", "ai_confidence")
    op.drop_column("leads", "lost_reason")
