"""Entitlement service — checks plan limits before allowing actions."""

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import EntitlementExceededError
from app.models.business import Business, BusinessMember
from app.models.domain import SocialAccount, Subscription, SubscriptionPlan, UsageRecord


class EntitlementService:
    """
    Single source of truth for "is this business allowed to do X?"
    Every feature calls this instead of scattering plan checks.
    """

    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_entitlements(self, business_id: UUID) -> dict:
        """Load the active plan's entitlements for a business."""
        result = await self.db.execute(
            select(SubscriptionPlan.entitlements)
            .join(Subscription, Subscription.plan_id == SubscriptionPlan.id)
            .where(
                Subscription.business_id == business_id,
                Subscription.status.in_(["trialing", "active"]),
            )
            .order_by(Subscription.created_at.desc())
            .limit(1)
        )
        row = result.scalar_one_or_none()
        if row is None:
            # No active subscription — return most restrictive defaults
            return {
                "max_social_accounts": 1,
                "max_staff_members": 0,
                "max_workspaces": 1,
                "monthly_ai_replies": 0,
                "monthly_content_generations": 0,
                "features": [],
            }
        return row

    async def check_max_staff(self, business_id: UUID) -> None:
        """Raise EntitlementExceededError if the business has hit max staff."""
        entitlements = await self.get_entitlements(business_id)
        max_staff = entitlements.get("max_staff_members", 0)

        # Count current active + invited staff (excluding owner)
        result = await self.db.execute(
            select(func.count(BusinessMember.id)).where(
                BusinessMember.business_id == business_id,
                BusinessMember.role == "staff",
                BusinessMember.status.in_(["active", "invited"]),
            )
        )
        current_count = result.scalar_one()

        if current_count >= max_staff:
            raise EntitlementExceededError("staff_members", current_count, max_staff)

    async def check_max_workspaces(self, user_id: UUID) -> None:
        """Raise EntitlementExceededError if user has hit max workspaces."""
        # Count businesses where user is owner
        result = await self.db.execute(
            select(func.count(BusinessMember.id)).where(
                BusinessMember.user_id == user_id,
                BusinessMember.role == "owner",
                BusinessMember.status == "active",
            )
        )
        current_count = result.scalar_one()

        # Get the highest plan the user has access to
        # For now, check against each business's subscription
        result = await self.db.execute(
            select(SubscriptionPlan.entitlements)
            .join(Subscription, Subscription.plan_id == SubscriptionPlan.id)
            .join(Business, Business.id == Subscription.business_id)
            .join(BusinessMember, BusinessMember.business_id == Business.id)
            .where(
                BusinessMember.user_id == user_id,
                BusinessMember.role == "owner",
                Subscription.status.in_(["trialing", "active"]),
            )
            .order_by(SubscriptionPlan.sort_order.desc())
            .limit(1)
        )
        row = result.scalar_one_or_none()
        max_workspaces = 1  # default
        if row:
            max_workspaces = row.get("max_workspaces", 1)

        if current_count >= max_workspaces:
            raise EntitlementExceededError("workspaces", current_count, max_workspaces)

    async def check_max_social_accounts(
        self, business_id: UUID, additional: int = 1
    ) -> None:
        """Raise EntitlementExceededError if connecting `additional` accounts exceeds limit."""
        entitlements = await self.get_entitlements(business_id)
        max_accounts = entitlements.get("max_social_accounts", 1)

        result = await self.db.execute(
            select(func.count(SocialAccount.id)).where(
                SocialAccount.business_id == business_id,
                SocialAccount.status != "disconnected",
            )
        )
        current_count = result.scalar_one()

        if current_count + additional > max_accounts:
            raise EntitlementExceededError(
                "social_accounts", current_count, max_accounts
            )

    async def check_feature(self, business_id: UUID, feature: str) -> bool:
        """Check if a business has access to a feature."""
        entitlements = await self.get_entitlements(business_id)
        features = entitlements.get("features", [])
        return feature in features

    async def _current_month_bounds(self) -> tuple[datetime, datetime]:
        now = datetime.now(timezone.utc)
        start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        if start.month == 12:
            end = start.replace(year=start.year + 1, month=1)
        else:
            end = start.replace(month=start.month + 1)
        return start, end

    async def get_ai_usage_summary(self, business_id: UUID) -> dict:
        """Return current monthly AI reply usage and allowance."""
        entitlements = await self.get_entitlements(business_id)
        limit_val = int(entitlements.get("monthly_ai_replies", 0))
        start, end = await self._current_month_bounds()

        res = await self.db.execute(
            select(UsageRecord).where(
                UsageRecord.business_id == business_id,
                UsageRecord.metric == "ai_replies",
                UsageRecord.period_start == start,
            )
        )
        rec = res.scalar_one_or_none()
        used = int(rec.count) if rec else 0
        return {
            "metric": "ai_replies",
            "used": used,
            "limit": limit_val,
            "remaining": max(0, limit_val - used),
            "period_start": start,
            "period_end": end,
        }

    async def check_ai_reply_allowance(self, business_id: UUID) -> bool:
        """Return True if the business still has monthly AI reply allowance remaining."""
        summary = await self.get_ai_usage_summary(business_id)
        return summary["used"] < summary["limit"]

    async def increment_ai_reply_usage(self, business_id: UUID, amount: int = 1) -> None:
        """Increment monthly AI reply counter in usage_records."""
        entitlements = await self.get_entitlements(business_id)
        limit_val = int(entitlements.get("monthly_ai_replies", 0))
        start, end = await self._current_month_bounds()

        res = await self.db.execute(
            select(UsageRecord).where(
                UsageRecord.business_id == business_id,
                UsageRecord.metric == "ai_replies",
                UsageRecord.period_start == start,
            )
        )
        rec = res.scalar_one_or_none()
        now = datetime.now(timezone.utc)
        if rec is None:
            rec = UsageRecord(
                business_id=business_id,
                metric="ai_replies",
                period_start=start,
                period_end=end,
                count=amount,
                limit_value=limit_val,
                last_recorded_at=now,
            )
            self.db.add(rec)
        else:
            rec.count = (rec.count or 0) + amount
            rec.limit_value = limit_val
            rec.last_recorded_at = now
        await self.db.flush()
