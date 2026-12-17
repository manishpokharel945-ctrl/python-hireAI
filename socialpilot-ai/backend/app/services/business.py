"""Business service — workspace CRUD, subscription creation, switching."""

from datetime import datetime, timedelta, timezone
from uuid import UUID

import structlog
from slugify import slugify
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.dependencies import resolve_permissions, set_rls_context
from app.core.exceptions import (
    BusinessAccessDeniedError,
    NotFoundError,
    PermissionDeniedError,
)
from app.models.business import Business, BusinessMember
from app.models.domain import AISetting, Subscription, SubscriptionPlan
from app.schemas.business import CreateBusinessRequest, UpdateBusinessRequest
from app.services.audit import AuditService
from app.services.entitlement import EntitlementService

settings = get_settings()
logger = structlog.get_logger(__name__)


class BusinessService:
    """Manages business workspaces."""

    def __init__(self, db: AsyncSession):
        self.db = db
        self.audit = AuditService(db)

    async def create_business(
        self,
        user_id: UUID,
        data: CreateBusinessRequest,
        *,
        ip: str | None = None,
    ) -> Business:
        """Create a new business workspace with the user as owner."""
        entitlement_service = EntitlementService(self.db)
        await entitlement_service.check_max_workspaces(user_id)

        base_slug = slugify(data.name, max_length=200) or "business"
        slug = base_slug
        counter = 1
        while True:
            result = await self.db.execute(
                select(Business).where(Business.slug == slug)
            )
            if result.scalar_one_or_none() is None:
                break
            slug = f"{base_slug}-{counter}"
            counter += 1

        business = Business(
            name=data.name,
            slug=slug,
            category=data.category,
            description=data.description,
            country=data.country,
            timezone=data.timezone,
            currency=data.currency,
            phone=data.phone,
            email=data.email,
            address=data.address,
            website=data.website,
        )
        self.db.add(business)
        await self.db.flush()

        # Bind RLS context to the newly created business for remaining inserts in this tx
        await set_rls_context(self.db, business_id=business.id, user_id=user_id)

        member = BusinessMember(
            business_id=business.id,
            user_id=user_id,
            role="owner",
            status="active",
            joined_at=datetime.now(timezone.utc),
        )
        self.db.add(member)

        ai_settings = AISetting(business_id=business.id)
        self.db.add(ai_settings)

        result = await self.db.execute(
            select(SubscriptionPlan).where(SubscriptionPlan.code == "starter")
        )
        plan = result.scalar_one_or_none()
        if plan:
            now = datetime.now(timezone.utc)
            subscription = Subscription(
                business_id=business.id,
                plan_id=plan.id,
                status="trialing",
                current_period_start=now,
                current_period_end=now + timedelta(days=14),
            )
            self.db.add(subscription)

        await self.audit.log(
            "business.created",
            actor_user_id=user_id,
            business_id=business.id,
            entity_type="business",
            entity_id=str(business.id),
            metadata={"name": business.name},
            ip=ip,
        )

        await self.db.commit()
        await self.db.refresh(business)
        return business

    async def list_user_businesses(self, user_id: UUID) -> list[Business]:
        """List all businesses the user is an active member of."""
        await set_rls_context(self.db, user_id=user_id)
        result = await self.db.execute(
            select(Business)
            .join(BusinessMember, BusinessMember.business_id == Business.id)
            .where(
                BusinessMember.user_id == user_id,
                BusinessMember.status == "active",
                Business.deleted_at.is_(None),
            )
            .order_by(Business.created_at)
        )
        return list(result.scalars().all())

    async def get_business(self, business_id: UUID) -> Business:
        """Get a single business by ID."""
        result = await self.db.execute(
            select(Business).where(
                Business.id == business_id,
                Business.deleted_at.is_(None),
            )
        )
        business = result.scalar_one_or_none()
        if business is None:
            raise NotFoundError("Business", str(business_id))
        return business

    async def switch_business(
        self,
        business_id: UUID,
        user_id: UUID,
        *,
        ip: str | None = None,
    ) -> tuple[Business, BusinessMember, list[str]]:
        """Switch active business and return business + membership + resolved permissions."""
        business = await self.get_business(business_id)
        await set_rls_context(self.db, business_id=business_id, user_id=user_id)

        result = await self.db.execute(
            select(BusinessMember).where(
                BusinessMember.business_id == business_id,
                BusinessMember.user_id == user_id,
                BusinessMember.status == "active",
            )
        )
        member = result.scalar_one_or_none()
        if member is None:
            raise BusinessAccessDeniedError()

        permissions = resolve_permissions(member.role, member.permissions)

        await self.audit.log(
            "business.switched",
            actor_user_id=user_id,
            business_id=business_id,
            entity_type="business",
            entity_id=str(business_id),
            ip=ip,
        )
        await self.db.commit()
        return business, member, permissions

    async def update_business(
        self,
        business_id: UUID,
        user_id: UUID,
        data: UpdateBusinessRequest,
        *,
        ip: str | None = None,
    ) -> Business:
        """Update business profile fields."""
        business = await self.get_business(business_id)
        update_data = data.model_dump(exclude_unset=True)

        for field, value in update_data.items():
            setattr(business, field, value)

        if "name" in update_data and data.name:
            base_slug = slugify(data.name, max_length=200) or "business"
            slug = base_slug
            counter = 1
            while True:
                result = await self.db.execute(
                    select(Business).where(
                        Business.slug == slug,
                        Business.id != business_id,
                    )
                )
                if result.scalar_one_or_none() is None:
                    break
                slug = f"{base_slug}-{counter}"
                counter += 1
            business.slug = slug

        await self.audit.log(
            "business.updated",
            actor_user_id=user_id,
            business_id=business_id,
            entity_type="business",
            entity_id=str(business_id),
            metadata=update_data,
            ip=ip,
        )

        await self.db.commit()
        await self.db.refresh(business)
        return business

    async def soft_delete_business(
        self,
        business_id: UUID,
        user_id: UUID,
        *,
        ip: str | None = None,
    ) -> None:
        """Soft-delete a business (owner only)."""
        result = await self.db.execute(
            select(BusinessMember).where(
                BusinessMember.business_id == business_id,
                BusinessMember.user_id == user_id,
                BusinessMember.role == "owner",
                BusinessMember.status == "active",
            )
        )
        if result.scalar_one_or_none() is None:
            raise PermissionDeniedError("Only the owner can delete a business")

        business = await self.get_business(business_id)
        business.deleted_at = datetime.now(timezone.utc)
        business.status = "deleted"

        await self.audit.log(
            "business.deleted",
            actor_user_id=user_id,
            business_id=business_id,
            entity_type="business",
            entity_id=str(business_id),
            ip=ip,
        )
        await self.db.commit()
