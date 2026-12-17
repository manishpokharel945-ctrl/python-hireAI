"""Real-data analytics and atomic usage accounting for Milestone 6."""

from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import TenantContext
from app.models.domain import (
    AIRun,
    ContentPost,
    Conversation,
    Lead,
    Message,
    ScheduledPost,
    SocialAccount,
    UsageRecord,
)


def _parse_range(from_value: datetime | None, to_value: datetime | None) -> tuple[datetime, datetime]:
    to = to_value or datetime.now(timezone.utc)
    from_dt = from_value or (to - timedelta(days=30))
    if from_dt.tzinfo is None:
        from_dt = from_dt.replace(tzinfo=timezone.utc)
    if to.tzinfo is None:
        to = to.replace(tzinfo=timezone.utc)
    return from_dt, to


class AnalyticsService:
    def __init__(self, db: AsyncSession, ctx: TenantContext):
        self.db = db
        self.ctx = ctx

    async def overview(
        self,
        from_value: datetime | None,
        to_value: datetime | None,
        platform: str | None = None,
        account: UUID | None = None,
    ) -> dict[str, Any]:
        start, end = _parse_range(from_value, to_value)
        message_stmt = select(func.count(Message.id)).join(
            Conversation, Message.conversation_id == Conversation.id
        ).where(
            Conversation.business_id == self.ctx.business_id,
            Message.created_at >= start,
            Message.created_at <= end,
        )
        if account:
            message_stmt = message_stmt.where(Message.social_account_id == account)
        if platform:
            message_stmt = message_stmt.join(SocialAccount, Conversation.social_account_id == SocialAccount.id).where(SocialAccount.platform == platform)

        incoming = (await self.db.execute(message_stmt.where(Message.direction == "inbound"))).scalar_one()
        outgoing = (await self.db.execute(message_stmt.where(Message.direction == "outbound"))).scalar_one()
        open_count = (await self.db.execute(select(func.count(Conversation.id)).where(
            Conversation.business_id == self.ctx.business_id,
            Conversation.status != "resolved",
        ))).scalar_one()
        resolved_count = (await self.db.execute(select(func.count(Conversation.id)).where(
            Conversation.business_id == self.ctx.business_id,
            Conversation.status == "resolved",
        ))).scalar_one()
        lead_count = (await self.db.execute(select(func.count(Lead.id)).where(
            Lead.business_id == self.ctx.business_id,
            Lead.created_at >= start,
            Lead.created_at <= end,
        ))).scalar_one()
        connected = (await self.db.execute(select(func.count(SocialAccount.id)).where(
            SocialAccount.business_id == self.ctx.business_id,
            SocialAccount.status != "disconnected",
        ))).scalar_one()
        scheduled = (await self.db.execute(select(func.count(ScheduledPost.id)).where(
            ScheduledPost.business_id == self.ctx.business_id,
            ScheduledPost.status == "scheduled",
        ))).scalar_one()
        published = (await self.db.execute(select(func.count(ScheduledPost.id)).where(
            ScheduledPost.business_id == self.ctx.business_id,
            ScheduledPost.status == "published",
            ScheduledPost.published_at >= start,
            ScheduledPost.published_at <= end,
        ))).scalar_one()

        return {
            "data": {
                "connected_accounts": connected,
                "incoming_messages": incoming,
                "outgoing_messages": outgoing,
                "open_conversations": open_count,
                "resolved_conversations": resolved_count,
                "lead_count": lead_count,
                "scheduled_posts": scheduled,
                "published_posts": published,
            },
            "metadata": {
                "source": "application",
                "source_label": "Application-derived",
                "freshness": datetime.now(timezone.utc),
                "definition": "Counts are computed from records stored by SocialPilot within the requested date range.",
            },
        }

    async def messages(
        self, from_value: datetime | None, to_value: datetime | None, platform: str | None = None, account: UUID | None = None
    ) -> dict[str, Any]:
        start, end = _parse_range(from_value, to_value)
        stmt = select(
            func.date(Message.created_at),
            Message.direction,
            func.count(Message.id),
        ).join(Conversation, Message.conversation_id == Conversation.id).where(
            Conversation.business_id == self.ctx.business_id,
            Message.created_at >= start,
            Message.created_at <= end,
        ).group_by(func.date(Message.created_at), Message.direction).order_by(func.date(Message.created_at))
        if account:
            stmt = stmt.where(Message.social_account_id == account)
        if platform:
            stmt = stmt.join(SocialAccount, Conversation.social_account_id == SocialAccount.id).where(SocialAccount.platform == platform)
        rows = (await self.db.execute(stmt)).all()
        return {
            "data": {
                "series": [{"date": str(row[0]), "direction": row[1], "count": row[2]} for row in rows],
                "comparison": "previous_period",
            },
            "metadata": {
                "source": "application",
                "source_label": "Application-derived",
                "freshness": datetime.now(timezone.utc),
                "definition": "Message volume by UTC calendar day; direction is inbound or outbound.",
            },
        }

    async def leads(self, from_value: datetime | None, to_value: datetime | None) -> dict[str, Any]:
        start, end = _parse_range(from_value, to_value)
        rows = (await self.db.execute(
            select(Lead.status, func.count(Lead.id)).where(
                Lead.business_id == self.ctx.business_id,
                Lead.created_at >= start,
                Lead.created_at <= end,
            ).group_by(Lead.status)
        )).all()
        sources = (await self.db.execute(
            select(func.coalesce(Lead.source, "unknown"), func.count(Lead.id)).where(
                Lead.business_id == self.ctx.business_id,
                Lead.created_at >= start,
                Lead.created_at <= end,
            ).group_by(Lead.source)
        )).all()
        return {
            "data": {
                "by_status": [{"status": row[0], "count": row[1]} for row in rows],
                "by_source": [{"source": row[0], "count": row[1]} for row in sources],
            },
            "metadata": {
                "source": "application",
                "source_label": "Application-derived",
                "freshness": datetime.now(timezone.utc),
                "definition": "Leads created in the selected period; conversion counts only human-verified converted leads.",
            },
        }

    async def content(self, from_value: datetime | None, to_value: datetime | None) -> dict[str, Any]:
        start, end = _parse_range(from_value, to_value)
        posts = (await self.db.execute(select(ContentPost.status, func.count(ContentPost.id)).where(
            ContentPost.business_id == self.ctx.business_id,
            ContentPost.created_at >= start,
            ContentPost.created_at <= end,
        ).group_by(ContentPost.status))).all()
        return {
            "data": {"by_status": [{"status": row[0], "count": row[1]} for row in posts]},
            "metadata": {
                "source": "application",
                "source_label": "Application-derived",
                "freshness": datetime.now(timezone.utc),
                "definition": "Posts created through SocialPilot, grouped by workflow status.",
            },
        }

    async def ai(self, from_value: datetime | None, to_value: datetime | None) -> dict[str, Any]:
        start, end = _parse_range(from_value, to_value)
        rows = (await self.db.execute(select(
            func.count(AIRun.id),
            func.avg(AIRun.confidence),
            func.coalesce(func.sum(AIRun.prompt_tokens), 0),
            func.coalesce(func.sum(AIRun.completion_tokens), 0),
        ).where(
            AIRun.business_id == self.ctx.business_id,
            AIRun.created_at >= start,
            AIRun.created_at <= end,
        ))).one()
        return {
            "data": {
                "runs": rows[0],
                "average_confidence": round(float(rows[1] or 0), 3),
                "prompt_tokens": rows[2],
                "completion_tokens": rows[3],
            },
            "metadata": {
                "source": "application",
                "source_label": "Application-derived",
                "freshness": datetime.now(timezone.utc),
                "definition": "AI runs and token counts stored by SocialPilot.",
            },
        }

    async def team(self, from_value: datetime | None, to_value: datetime | None) -> dict[str, Any]:
        start, end = _parse_range(from_value, to_value)
        rows = (await self.db.execute(select(
            Conversation.assigned_to,
            func.count(Conversation.id),
        ).where(
            Conversation.business_id == self.ctx.business_id,
            Conversation.created_at >= start,
            Conversation.created_at <= end,
            Conversation.assigned_to.is_not(None),
        ).group_by(Conversation.assigned_to))).all()
        return {
            "data": {"handled": [{"staff_user_id": str(row[0]), "conversation_count": row[1]} for row in rows]},
            "metadata": {
                "source": "application",
                "source_label": "Application-derived",
                "freshness": datetime.now(timezone.utc),
                "definition": "Assigned conversations created in the selected period.",
            },
        }


async def increment_usage(
    db: AsyncSession,
    business_id: UUID,
    metric: str,
    amount: int = 1,
    limit_value: int | None = None,
) -> int:
    now = datetime.now(timezone.utc)
    period_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    if period_start.month == 12:
        period_end = period_start.replace(year=period_start.year + 1, month=1)
    else:
        period_end = period_start.replace(month=period_start.month + 1)
    stmt = insert(UsageRecord).values(
        business_id=business_id,
        metric=metric,
        period_start=period_start,
        period_end=period_end,
        count=amount,
        limit_value=limit_value,
        last_recorded_at=now,
    ).on_conflict_do_update(
        constraint="uq_usage_record",
        set={
            "count": UsageRecord.count + amount,
            "limit_value": limit_value,
            "last_recorded_at": now,
            "updated_at": now,
        },
    ).returning(UsageRecord.count)
    result = await db.execute(stmt)
    await db.commit()
    return int(result.scalar_one())
