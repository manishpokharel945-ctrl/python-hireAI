"""Team service — member management, invitations."""

from datetime import datetime, timezone
from uuid import UUID

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.dependencies import TenantContext, set_rls_context
from app.core.exceptions import (
    AuthenticationError,
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
    ValidationError,
)
from app.core.security import generate_secure_token, hash_password
from app.integrations.email.backend import get_email_backend
from app.models.business import BusinessMember
from app.models.user import User
from app.repositories import BusinessMemberRepository
from app.services.audit import AuditService
from app.services.auth import _validate_password_policy
from app.services.entitlement import EntitlementService

settings = get_settings()
logger = structlog.get_logger(__name__)


class TeamService:
    """Manages team members and invitations."""

    def __init__(self, db: AsyncSession, ctx: TenantContext | None = None):
        self.db = db
        self.ctx = ctx
        self.audit = AuditService(db)
        self.member_repo = BusinessMemberRepository(db, ctx) if ctx else None

    async def list_members(self, business_id: UUID) -> list[dict]:
        """List all members of a business with user info."""
        result = await self.db.execute(
            select(BusinessMember, User)
            .outerjoin(User, User.id == BusinessMember.user_id)
            .where(BusinessMember.business_id == business_id)
            .order_by(BusinessMember.role, BusinessMember.created_at)
        )
        members = []
        for member, user in result.all():
            members.append({
                "id": member.id,
                "business_id": member.business_id,
                "user_id": member.user_id,
                "role": member.role,
                "permissions": member.permissions,
                "status": member.status,
                "invited_at": member.invited_at,
                "joined_at": member.joined_at,
                "created_at": member.created_at,
                "user_email": user.email if user else None,
                "user_full_name": user.full_name if user else None,
                "user_avatar_url": user.avatar_url if user else None,
                "invitation_email": member.invitation_email,
            })
        return members

    async def invite_staff(
        self,
        business_id: UUID,
        inviter_id: UUID,
        email: str,
        role: str = "staff",
        permissions: dict | None = None,
        *,
        ip: str | None = None,
    ) -> BusinessMember:
        """Invite a staff member by email."""
        normalized_email = email.lower().strip()

        entitlement_service = EntitlementService(self.db)
        await entitlement_service.check_max_staff(business_id)

        # Check if user with this email is already an active/invited member
        result = await self.db.execute(
            select(BusinessMember)
            .join(User, User.id == BusinessMember.user_id)
            .where(
                BusinessMember.business_id == business_id,
                User.email == normalized_email,
                BusinessMember.status.in_(["active", "invited"]),
            )
        )
        if result.scalar_one_or_none():
            raise ConflictError("This user is already a member of this business")

        if self.member_repo:
            existing_invite = await self.member_repo.get_invited_by_email(normalized_email)
        else:
            res = await self.db.execute(
                select(BusinessMember).where(
                    BusinessMember.business_id == business_id,
                    BusinessMember.invitation_email == normalized_email,
                    BusinessMember.status == "invited",
                )
            )
            existing_invite = res.scalar_one_or_none()
        if existing_invite:
            raise ConflictError("An invitation has already been sent to this email")

        result = await self.db.execute(
            select(User).where(User.email == normalized_email)
        )
        existing_user = result.scalar_one_or_none()

        token = generate_secure_token()
        member_kwargs = {
            "user_id": existing_user.id if existing_user else None,
            "role": role,
            "permissions": permissions,
            "status": "invited",
            "invited_by": inviter_id,
            "invitation_token": token,
            "invitation_email": normalized_email,
            "invited_at": datetime.now(timezone.utc),
        }

        if self.member_repo:
            member = await self.member_repo.create(**member_kwargs)
        else:
            member = BusinessMember(business_id=business_id, **member_kwargs)
            self.db.add(member)
            await self.db.flush()

        email_backend = get_email_backend()
        invite_url = f"{settings.frontend_url}/invite/accept?token={token}"
        await email_backend.send(
            to=normalized_email,
            subject="You've been invited to join a team on SocialPilot AI",
            body_text=(
                f"You've been invited to join a business workspace on SocialPilot AI.\n\n"
                f"Accept the invitation:\n{invite_url}\n\n"
                f"— SocialPilot AI"
            ),
        )

        await self.audit.log(
            "team.member_invited",
            actor_user_id=inviter_id,
            business_id=business_id,
            entity_type="business_member",
            entity_id=str(member.id),
            metadata={"email": normalized_email, "role": role},
            ip=ip,
        )

        await self.db.commit()
        await self.db.refresh(member)
        return member

    async def accept_invite(
        self,
        token: str,
        user_id: UUID | None = None,
        user_email: str | None = None,
        full_name: str | None = None,
        password: str | None = None,
        *,
        ip: str | None = None,
    ) -> BusinessMember:
        """Accept an invitation. Existing users must authenticate; new users provide full_name + password."""
        await set_rls_context(self.db, invitation_token=token)

        result = await self.db.execute(
            select(BusinessMember).where(
                BusinessMember.invitation_token == token,
                BusinessMember.status == "invited",
            )
        )
        member = result.scalar_one_or_none()
        if member is None:
            raise NotFoundError("Invitation")

        invite_email = (member.invitation_email or "").lower().strip()

        if user_id:
            if user_email and invite_email and user_email.lower().strip() != invite_email:
                raise PermissionDeniedError(
                    "This invitation was sent to a different email address"
                )
            actual_user_id = user_id
        else:
            result = await self.db.execute(
                select(User).where(User.email == invite_email)
            )
            existing_user = result.scalar_one_or_none()
            if existing_user:
                raise AuthenticationError(
                    "An account with this email already exists — please sign in to accept the invitation"
                )
            if not full_name or not password:
                raise ValidationError(
                    "New users must provide full_name and password to accept an invitation"
                )
            _validate_password_policy(password)
            new_user = User(
                email=invite_email,
                password_hash=hash_password(password),
                full_name=full_name.strip(),
                email_verified_at=datetime.now(timezone.utc),
            )
            self.db.add(new_user)
            await self.db.flush()
            actual_user_id = new_user.id

        # Bind business context for audit log and update
        await set_rls_context(
            self.db,
            business_id=member.business_id,
            user_id=actual_user_id,
            invitation_token=token,
        )

        member.user_id = actual_user_id
        member.status = "active"
        member.joined_at = datetime.now(timezone.utc)
        member.invitation_token = None

        await self.audit.log(
            "team.invite_accepted",
            actor_user_id=actual_user_id,
            business_id=member.business_id,
            entity_type="business_member",
            entity_id=str(member.id),
            ip=ip,
        )

        await self.db.commit()
        await self.db.refresh(member)
        return member

    async def update_member_role(
        self,
        business_id: UUID,
        member_id: UUID,
        new_role: str,
        actor_id: UUID,
        *,
        ip: str | None = None,
    ) -> BusinessMember:
        """Change a member's role."""
        member = (
            await self.member_repo.get_by_id(member_id)
            if self.member_repo
            else (
                await self.db.execute(
                    select(BusinessMember).where(
                        BusinessMember.id == member_id,
                        BusinessMember.business_id == business_id,
                    )
                )
            ).scalar_one_or_none()
        )
        if member is None:
            raise NotFoundError("Member")

        if member.user_id == actor_id:
            raise ValidationError("You cannot change your own role")

        member.role = new_role
        await self.audit.log(
            "team.role_changed",
            actor_user_id=actor_id,
            business_id=business_id,
            entity_type="business_member",
            entity_id=str(member_id),
            metadata={"new_role": new_role},
            ip=ip,
        )
        await self.db.commit()
        await self.db.refresh(member)
        return member

    async def update_member_permissions(
        self,
        business_id: UUID,
        member_id: UUID,
        permissions: dict,
        actor_id: UUID,
        *,
        ip: str | None = None,
    ) -> BusinessMember:
        """Update a staff member's custom permissions."""
        member = (
            await self.member_repo.get_by_id(member_id)
            if self.member_repo
            else (
                await self.db.execute(
                    select(BusinessMember).where(
                        BusinessMember.id == member_id,
                        BusinessMember.business_id == business_id,
                    )
                )
            ).scalar_one_or_none()
        )
        if member is None:
            raise NotFoundError("Member")

        if member.role == "owner":
            raise ValidationError("Cannot customize permissions for the owner role")

        member.permissions = permissions
        await self.audit.log(
            "team.permissions_changed",
            actor_user_id=actor_id,
            business_id=business_id,
            entity_type="business_member",
            entity_id=str(member_id),
            metadata={"permissions": permissions},
            ip=ip,
        )
        await self.db.commit()
        await self.db.refresh(member)
        return member

    async def remove_member(
        self,
        business_id: UUID,
        member_id: UUID,
        actor_id: UUID,
        *,
        ip: str | None = None,
    ) -> None:
        """Remove or suspend a member from the business."""
        member = (
            await self.member_repo.get_by_id(member_id)
            if self.member_repo
            else (
                await self.db.execute(
                    select(BusinessMember).where(
                        BusinessMember.id == member_id,
                        BusinessMember.business_id == business_id,
                    )
                )
            ).scalar_one_or_none()
        )
        if member is None:
            raise NotFoundError("Member")

        if member.user_id == actor_id:
            raise ValidationError("You cannot remove yourself")

        if member.role == "owner":
            raise PermissionDeniedError("Cannot remove the business owner")

        member.status = "suspended"
        await self.audit.log(
            "team.member_removed",
            actor_user_id=actor_id,
            business_id=business_id,
            entity_type="business_member",
            entity_id=str(member_id),
            ip=ip,
        )
        await self.db.commit()
