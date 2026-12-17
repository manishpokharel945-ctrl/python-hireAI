"""Team API router — member management, invitations."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import (
    CurrentUser,
    TenantContext,
    get_optional_current_user,
    require_permission,
)
from app.schemas.auth import MessageResponse
from app.schemas.team import (
    AcceptInviteRequest,
    InviteStaffRequest,
    MemberListResponse,
    MemberResponse,
    UpdateMemberPermissionsRequest,
    UpdateMemberRoleRequest,
)
from app.services.team import TeamService

router = APIRouter()


@router.get("/members", response_model=MemberListResponse)
async def list_members(
    ctx: Annotated[TenantContext, Depends(require_permission("team.view"))],
    db: AsyncSession = Depends(get_db),
):
    """List all members of the current business."""
    service = TeamService(db, ctx)
    members = await service.list_members(ctx.business_id)
    return MemberListResponse(items=members, total=len(members))


@router.post("/invite", response_model=MemberResponse, status_code=201)
async def invite_staff(
    request: Request,
    body: InviteStaffRequest,
    ctx: Annotated[TenantContext, Depends(require_permission("team.manage"))],
    db: AsyncSession = Depends(get_db),
):
    """Invite a staff member by email."""
    service = TeamService(db, ctx)
    member = await service.invite_staff(
        ctx.business_id,
        ctx.user_id,
        body.email,
        body.role,
        body.permissions,
        ip=request.client.host if request.client else None,
    )
    return MemberResponse(
        id=member.id,
        business_id=member.business_id,
        user_id=member.user_id,
        role=member.role,
        permissions=member.permissions,
        status=member.status,
        invited_at=member.invited_at,
        joined_at=member.joined_at,
        created_at=member.created_at,
        invitation_email=member.invitation_email,
    )


@router.post("/invitations/{token}/accept", response_model=MessageResponse)
async def accept_invite(
    request: Request,
    token: str,
    body: AcceptInviteRequest | None = None,
    current_user: CurrentUser | None = Depends(get_optional_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Accept a team invitation. Authenticated existing users or new users."""
    service = TeamService(db)
    await service.accept_invite(
        token,
        user_id=current_user.id if current_user else None,
        user_email=current_user.email if current_user else None,
        full_name=body.full_name if body else None,
        password=body.password if body else None,
        ip=request.client.host if request.client else None,
    )
    return MessageResponse(message="Invitation accepted successfully")


@router.patch("/members/{member_id}/role", response_model=MemberResponse)
async def update_member_role(
    request: Request,
    member_id: UUID,
    body: UpdateMemberRoleRequest,
    ctx: Annotated[TenantContext, Depends(require_permission("team.manage"))],
    db: AsyncSession = Depends(get_db),
):
    """Change a member's role."""
    service = TeamService(db, ctx)
    member = await service.update_member_role(
        ctx.business_id,
        member_id,
        body.role,
        ctx.user_id,
        ip=request.client.host if request.client else None,
    )
    return MemberResponse(
        id=member.id,
        business_id=member.business_id,
        user_id=member.user_id,
        role=member.role,
        permissions=member.permissions,
        status=member.status,
        invited_at=member.invited_at,
        joined_at=member.joined_at,
        created_at=member.created_at,
    )


@router.patch("/members/{member_id}/permissions", response_model=MemberResponse)
async def update_member_permissions(
    request: Request,
    member_id: UUID,
    body: UpdateMemberPermissionsRequest,
    ctx: Annotated[TenantContext, Depends(require_permission("team.manage_permissions"))],
    db: AsyncSession = Depends(get_db),
):
    """Update a staff member's custom permissions."""
    service = TeamService(db, ctx)
    member = await service.update_member_permissions(
        ctx.business_id,
        member_id,
        body.permissions,
        ctx.user_id,
        ip=request.client.host if request.client else None,
    )
    return MemberResponse(
        id=member.id,
        business_id=member.business_id,
        user_id=member.user_id,
        role=member.role,
        permissions=member.permissions,
        status=member.status,
        invited_at=member.invited_at,
        joined_at=member.joined_at,
        created_at=member.created_at,
    )


@router.delete("/members/{member_id}", response_model=MessageResponse)
async def remove_member(
    request: Request,
    member_id: UUID,
    ctx: Annotated[TenantContext, Depends(require_permission("team.manage"))],
    db: AsyncSession = Depends(get_db),
):
    """Remove a member from the business."""
    service = TeamService(db, ctx)
    await service.remove_member(
        ctx.business_id,
        member_id,
        ctx.user_id,
        ip=request.client.host if request.client else None,
    )
    return MessageResponse(message="Member has been removed")
