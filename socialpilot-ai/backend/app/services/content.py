"""Content Studio, approval workflow, scheduling, and publishing service."""

from datetime import datetime, timezone
from typing import Any
from uuid import UUID

import structlog
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.llm import LLMClient
from app.core.dependencies import TenantContext
from app.core.exceptions import NotFoundError, ValidationError
from app.models.domain import ContentPost, ScheduledPost, SocialAccount
from app.schemas.content import (
    ApprovalRequest,
    ContentPostCreate,
    ContentPostUpdate,
    ContentGenerateRequest,
    SchedulePostRequest,
)

logger = structlog.get_logger(__name__)


def _serialize_post(post: ContentPost, schedules: list[ScheduledPost] | None = None) -> dict[str, Any]:
    return {
        "id": post.id,
        "business_id": post.business_id,
        "created_by": post.created_by,
        "title": post.title,
        "caption": post.caption,
        "hashtags": post.hashtags,
        "media": post.media,
        "target_platforms": post.target_platforms,
        "content_type": post.content_type,
        "language": post.language,
        "tone": post.tone,
        "objective": post.objective,
        "status": post.status,
        "approved_by": post.approved_by,
        "approved_at": post.approved_at,
        "ai_generated": post.ai_generated,
        "generation_metadata": post.generation_metadata,
        "created_at": post.created_at,
        "updated_at": post.updated_at,
        "schedules": schedules or [],
    }


class ContentService:
    def __init__(self, db: AsyncSession, ctx: TenantContext):
        self.db = db
        self.ctx = ctx

    async def list_posts(self, status: str | None = None) -> list[dict[str, Any]]:
        query = select(ContentPost).where(
            ContentPost.business_id == self.ctx.business_id
        ).order_by(ContentPost.created_at.desc())
        if status:
            query = query.where(ContentPost.status == status)
        posts = list((await self.db.execute(query)).scalars().all())
        if not posts:
            return []
        result = []
        for post in posts:
            schedules = list((await self.db.execute(
                select(ScheduledPost).where(ScheduledPost.content_post_id == post.id)
            )).scalars().all())
            result.append(_serialize_post(post, schedules))
        return result

    async def get_post(self, post_id: UUID) -> dict[str, Any]:
        post = (await self.db.execute(select(ContentPost).where(
            ContentPost.id == post_id,
            ContentPost.business_id == self.ctx.business_id,
        ))).scalar_one_or_none()
        if not post:
            raise NotFoundError("Content post", str(post_id))
        schedules = list((await self.db.execute(
            select(ScheduledPost).where(ScheduledPost.content_post_id == post.id)
        )).scalars().all())
        return _serialize_post(post, schedules)

    async def create_post(self, body: ContentPostCreate) -> dict[str, Any]:
        post = ContentPost(
            business_id=self.ctx.business_id,
            created_by=self.ctx.user_id,
            title=body.title,
            caption=body.caption,
            hashtags=body.hashtags,
            media=body.media,
            target_platforms=body.target_platforms,
            content_type=body.content_type,
            language=body.language,
            tone=body.tone,
            objective=body.objective,
            status="draft",
        )
        self.db.add(post)
        await self.db.commit()
        await self.db.refresh(post)
        return _serialize_post(post)

    async def update_post(self, post_id: UUID, body: ContentPostUpdate) -> dict[str, Any]:
        post = (await self.db.execute(select(ContentPost).where(
            ContentPost.id == post_id,
            ContentPost.business_id == self.ctx.business_id,
        ))).scalar_one_or_none()
        if not post:
            raise NotFoundError("Content post", str(post_id))
        if post.status not in ("draft", "rejected"):
            raise ValidationError("Only draft or rejected posts can be edited")
        for field, value in body.model_dump(exclude_unset=True).items():
            setattr(post, field, value)
        await self.db.commit()
        await self.db.refresh(post)
        return await self.get_post(post.id)

    async def delete_post(self, post_id: UUID) -> None:
        post = (await self.db.execute(select(ContentPost).where(
            ContentPost.id == post_id,
            ContentPost.business_id == self.ctx.business_id,
        ))).scalar_one_or_none()
        if not post:
            raise NotFoundError("Content post", str(post_id))
        if post.status in ("scheduled", "published"):
            raise ValidationError("Scheduled or published posts cannot be deleted")
        await self.db.delete(post)
        await self.db.commit()

    async def generate(self, body: ContentGenerateRequest) -> dict[str, Any]:
        llm = LLMClient()
        prompt = (
            f"Create a social media post for {body.platform}. "
            f"Language: {body.language}. Tone: {body.tone}. "
            f"Objective: {body.objective or 'engage customers'}. "
            f"Brief: {body.brief}\n"
            "Return exactly:\nTITLE: ...\nCAPTION: ...\nHASHTAGS: comma-separated hashtags"
        )
        text = await llm.complete(prompt, max_tokens=700)
        title = ""
        caption = ""
        hashtags: list[str] = []
        for line in text.splitlines():
            if line.upper().startswith("TITLE:"):
                title = line.split(":", 1)[1].strip()
            elif line.upper().startswith("CAPTION:"):
                caption = line.split(":", 1)[1].strip()
            elif line.upper().startswith("HASHTAGS:"):
                hashtags = [
                    h.strip() if h.strip().startswith("#") else f"#{h.strip().lstrip('#')}"
                    for h in line.split(":", 1)[1].split(",")
                    if h.strip()
                ]
        if not caption:
            caption = text.strip()
        try:
            from app.services.analytics import increment_usage
            await increment_usage(self.db, self.ctx.business_id, "content_generations", 1)
        except Exception:
            pass
        return {"title": title or "Social post", "caption": caption, "hashtags": hashtags}

    async def submit_for_approval(self, post_id: UUID) -> dict[str, Any]:
        post = (await self.db.execute(select(ContentPost).where(
            ContentPost.id == post_id,
            ContentPost.business_id == self.ctx.business_id,
        ))).scalar_one_or_none()
        if not post:
            raise NotFoundError("Content post", str(post_id))
        post.status = "pending_approval"
        await self.db.commit()
        await self.db.refresh(post)
        return await self.get_post(post.id)

    async def approve_post(self, post_id: UUID) -> dict[str, Any]:
        post = (await self.db.execute(select(ContentPost).where(
            ContentPost.id == post_id,
            ContentPost.business_id == self.ctx.business_id,
        ))).scalar_one_or_none()
        if not post:
            raise NotFoundError("Content post", str(post_id))
        post.status = "approved"
        post.approved_by = self.ctx.user_id
        post.approved_at = datetime.now(timezone.utc)
        await self.db.commit()
        await self.db.refresh(post)
        return await self.get_post(post.id)

    async def reject_post(self, post_id: UUID, body: ApprovalRequest) -> dict[str, Any]:
        post = (await self.db.execute(select(ContentPost).where(
            ContentPost.id == post_id,
            ContentPost.business_id == self.ctx.business_id,
        ))).scalar_one_or_none()
        if not post:
            raise NotFoundError("Content post", str(post_id))
        post.status = "rejected"
        post.generation_metadata = {
            **(post.generation_metadata or {}),
            "rejection_reason": body.reason,
        }
        await self.db.commit()
        await self.db.refresh(post)
        return await self.get_post(post.id)

    async def schedule_post(self, post_id: UUID, body: SchedulePostRequest) -> dict[str, Any]:
        post = (await self.db.execute(select(ContentPost).where(
            ContentPost.id == post_id,
            ContentPost.business_id == self.ctx.business_id,
        ))).scalar_one_or_none()
        if not post:
            raise NotFoundError("Content post", str(post_id))
        if post.status != "approved":
            raise ValidationError("Post must be approved before scheduling")

        now = datetime.now(timezone.utc)
        scheduled_for = body.scheduled_for
        if scheduled_for.tzinfo is None:
            scheduled_for = scheduled_for.replace(tzinfo=timezone.utc)
        if scheduled_for <= now:
            raise ValidationError("scheduled_for must be in the future")

        accounts = list((await self.db.execute(select(SocialAccount).where(
            SocialAccount.business_id == self.ctx.business_id,
            SocialAccount.id.in_(body.social_account_ids),
            SocialAccount.status == "connected",
        ))).scalars().all())
        found = {a.id for a in accounts}
        missing = [str(aid) for aid in body.social_account_ids if aid not in found]
        if missing:
            raise ValidationError(f"Invalid or disconnected social accounts: {', '.join(missing)}")

        for account in accounts:
            schedule = ScheduledPost(
                business_id=self.ctx.business_id,
                content_post_id=post.id,
                social_account_id=account.id,
                scheduled_for=scheduled_for,
                status="scheduled",
                idempotency_key=f"{post.id}:{account.id}:{scheduled_for.isoformat()}",
            )
            self.db.add(schedule)
        post.status = "scheduled"
        post.target_platforms = [account.platform for account in accounts]
        await self.db.commit()
        return await self.get_post(post.id)

    async def publish_now(self, post_id: UUID) -> dict[str, Any]:
        post = (await self.db.execute(select(ContentPost).where(
            ContentPost.id == post_id,
            ContentPost.business_id == self.ctx.business_id,
        ))).scalar_one_or_none()
        if not post:
            raise NotFoundError("Content post", str(post_id))
        if post.status != "approved":
            raise ValidationError("Post must be approved before publishing")
        raise ValidationError("Use schedule_post with at least one target social account")


async def process_due_scheduled_posts(db: AsyncSession) -> int:
    """Publish due scheduled posts. Adapters that cannot publish return explicit errors."""
    dialect = db.bind.dialect.name if db.bind else "postgresql"
    if dialect == "postgresql":
        await db.execute(text("SELECT set_config('app.bypass_rls', 'on', true)"))
    now = datetime.now(timezone.utc)
    result = await db.execute(select(ScheduledPost).where(
        ScheduledPost.status.in_(["scheduled", "retry"]),
        ScheduledPost.scheduled_for <= now,
    ))
    schedules = list(result.scalars().all())
    processed = 0
    for schedule in schedules:
        try:
            post = (await db.execute(select(ContentPost).where(
                ContentPost.id == schedule.content_post_id,
            ))).scalar_one_or_none()
            account = (await db.execute(select(SocialAccount).where(
                SocialAccount.id == schedule.social_account_id,
            ))).scalar_one_or_none()
            if not post or not account:
                schedule.status = "failed"
                schedule.last_error = "Post or social account no longer exists"
                continue
            from app.integrations.social.registry import get_adapter
            adapter = get_adapter(account.platform)
            platform_post_id = await adapter.publish_post(account, post)
            schedule.status = "published"
            schedule.platform_post_id = platform_post_id
            schedule.published_at = now
            schedule.last_error = None
            processed += 1
            try:
                from app.services.analytics import increment_usage
                await increment_usage(db, schedule.business_id, "published_posts", 1)
            except Exception:
                pass

            remaining = (await db.execute(select(ScheduledPost).where(
                ScheduledPost.content_post_id == post.id,
                ScheduledPost.status != "published",
            ))).scalars().all()
            if not remaining:
                post.status = "published"
        except Exception as exc:
            schedule.attempts += 1
            schedule.status = "retry" if schedule.attempts < 5 else "failed"
            schedule.last_error = str(exc)
            logger.warning(
                "scheduled_post_publish_failed",
                schedule_id=str(schedule.id),
                error=str(exc),
            )
    await db.commit()
    return processed
