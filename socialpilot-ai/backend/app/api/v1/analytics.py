from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import TenantContext, require_permission
from app.models.domain import AIRun, Conversation, Lead, ScheduledPost, SocialAccount, UsageRecord
from app.schemas.analytics import AnalyticsResponse
from app.services.analytics import AnalyticsService

router = APIRouter()


def _filters(
    from_value: datetime | None = Query(None, alias="from"),
    to_value: datetime | None = Query(None, alias="to"),
    platform: str | None = Query(None),
    account: UUID | None = Query(None),
):
    return from_value, to_value, platform, account


@router.get("/overview", response_model=AnalyticsResponse)
async def overview(
    ctx: Annotated[TenantContext, Depends(require_permission("analytics.view"))],
    from_value: datetime | None = Query(None, alias="from"),
    to_value: datetime | None = Query(None, alias="to"),
    platform: str | None = Query(None),
    account: UUID | None = Query(None),
    db: AsyncSession = Depends(get_db),
):
    return await AnalyticsService(db, ctx).overview(from_value, to_value, platform, account)


@router.get("/messages", response_model=AnalyticsResponse)
async def messages(
    ctx: Annotated[TenantContext, Depends(require_permission("analytics.view"))],
    from_value: datetime | None = Query(None, alias="from"),
    to_value: datetime | None = Query(None, alias="to"),
    platform: str | None = Query(None),
    account: UUID | None = Query(None),
    db: AsyncSession = Depends(get_db),
):
    return await AnalyticsService(db, ctx).messages(from_value, to_value, platform, account)


@router.get("/leads", response_model=AnalyticsResponse)
async def leads(
    ctx: Annotated[TenantContext, Depends(require_permission("analytics.view"))],
    from_value: datetime | None = Query(None, alias="from"),
    to_value: datetime | None = Query(None, alias="to"),
    db: AsyncSession = Depends(get_db),
):
    return await AnalyticsService(db, ctx).leads(from_value, to_value)


@router.get("/content", response_model=AnalyticsResponse)
async def content(
    ctx: Annotated[TenantContext, Depends(require_permission("analytics.view"))],
    from_value: datetime | None = Query(None, alias="from"),
    to_value: datetime | None = Query(None, alias="to"),
    db: AsyncSession = Depends(get_db),
):
    return await AnalyticsService(db, ctx).content(from_value, to_value)


@router.get("/ai", response_model=AnalyticsResponse)
async def ai(
    ctx: Annotated[TenantContext, Depends(require_permission("analytics.view"))],
    from_value: datetime | None = Query(None, alias="from"),
    to_value: datetime | None = Query(None, alias="to"),
    db: AsyncSession = Depends(get_db),
):
    return await AnalyticsService(db, ctx).ai(from_value, to_value)


@router.get("/team", response_model=AnalyticsResponse)
async def team(
    ctx: Annotated[TenantContext, Depends(require_permission("analytics.view"))],
    from_value: datetime | None = Query(None, alias="from"),
    to_value: datetime | None = Query(None, alias="to"),
    db: AsyncSession = Depends(get_db),
):
    return await AnalyticsService(db, ctx).team(from_value, to_value)


@router.get("/usage")
async def usage(
    ctx: Annotated[TenantContext, Depends(require_permission("billing.view"))],
    db: AsyncSession = Depends(get_db),
):
    rows = list((await db.execute(
        select(UsageRecord).where(
            UsageRecord.business_id == ctx.business_id,
        ).order_by(UsageRecord.period_start.desc(), UsageRecord.metric)
    )).scalars().all())
    return {
        "items": [
            {
                "metric": row.metric,
                "count": row.count,
                "limit": row.limit_value,
                "period_start": row.period_start,
                "period_end": row.period_end,
                "percentage": round(row.count / row.limit_value * 100, 1) if row.limit_value else None,
            }
            for row in rows
        ]
    }


@router.get("/dashboard")
async def dashboard(
    ctx: Annotated[TenantContext, Depends(require_permission("analytics.view"))],
    db: AsyncSession = Depends(get_db),
):
    now = datetime.now(datetime.now().astimezone().tzinfo)
    account_rows = list((await db.execute(
        select(SocialAccount).where(
            SocialAccount.business_id == ctx.business_id,
            SocialAccount.status != "disconnected",
        )
    )).scalars().all())
    needs_attention = sum(1 for account in account_rows if account.status != "connected")

    incoming = (await db.execute(select(func.count(Conversation.id)).where(
        Conversation.business_id == ctx.business_id,
        Conversation.status != "resolved",
    ))).scalar_one()
    pending = (await db.execute(select(func.count(AIRun.id)).where(
        AIRun.business_id == ctx.business_id,
        AIRun.approval_status == "pending",
    ))).scalar_one()
    potential = (await db.execute(select(func.count(Lead.id)).where(
        Lead.business_id == ctx.business_id,
        Lead.status.in_(["suggested", "new", "interested", "contacted", "negotiating"]),
    ))).scalar_one()
    overdue = (await db.execute(select(func.count(Lead.id)).where(
        Lead.business_id == ctx.business_id,
        Lead.follow_up_at.is_not(None),
        Lead.follow_up_at <= now,
        Lead.status.not_in(["converted", "lost", "dismissed"]),
    ))).scalar_one()
    scheduled = (await db.execute(select(func.count(ScheduledPost.id)).where(
        ScheduledPost.business_id == ctx.business_id,
        ScheduledPost.status == "scheduled",
    ))).scalar_one()
    published = (await db.execute(select(func.count(ScheduledPost.id)).where(
        ScheduledPost.business_id == ctx.business_id,
        ScheduledPost.status == "published",
    ))).scalar_one()
    unresolved = list((await db.execute(
        select(Conversation).where(
            Conversation.business_id == ctx.business_id,
            Conversation.status.in_(["waiting_for_staff", "new"]),
        ).order_by(Conversation.last_message_at.desc().nullslast()).limit(10)
    )).scalars().all())
    followups = list((await db.execute(
        select(Lead).where(
            Lead.business_id == ctx.business_id,
            Lead.follow_up_at.is_not(None),
            Lead.follow_up_at <= now,
            Lead.status.not_in(["converted", "lost", "dismissed"]),
        ).order_by(Lead.follow_up_at).limit(20)
    )).scalars().all())

    return {
        "cards": {
            "connected_accounts": len(account_rows),
            "accounts_needing_attention": needs_attention,
            "open_conversations": incoming,
            "pending_approvals": pending,
            "potential_leads": potential,
            "scheduled_posts": scheduled,
            "published_posts": published,
            "follow_ups_due": overdue,
        },
        "panels": {
            "conversations_needing_attention": [
                {
                    "id": str(conversation.id),
                    "status": conversation.status,
                    "last_message_at": conversation.last_message_at,
                    "assigned_to": str(conversation.assigned_to) if conversation.assigned_to else None,
                }
                for conversation in unresolved
            ],
            "follow_ups_due": [
                {
                    "id": str(lead.id),
                    "customer_id": str(lead.customer_id) if lead.customer_id else None,
                    "status": lead.status,
                    "follow_up_at": lead.follow_up_at,
                }
                for lead in followups
            ],
        },
        "metadata": {
            "source": "application",
            "source_label": "Application-derived",
            "freshness": datetime.now(datetime.now().astimezone().tzinfo),
            "definition": "Live counts from SocialPilot records; no platform-estimated or fabricated values.",
        },
    }
