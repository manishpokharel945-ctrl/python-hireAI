"""Team Pydantic schemas — invitations, members, permissions."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field


class InviteStaffRequest(BaseModel):
    email: EmailStr
    role: str = Field(default="staff", pattern="^staff$")
    permissions: dict | None = None


class AcceptInviteRequest(BaseModel):
    full_name: str | None = None
    password: str | None = Field(None, min_length=8, max_length=128)


class UpdateMemberRoleRequest(BaseModel):
    role: str = Field(..., pattern="^(owner|staff)$")


class UpdateMemberPermissionsRequest(BaseModel):
    permissions: dict = Field(
        ...,
        description='Format: {"granted": ["perm1"], "revoked": ["perm2"]}',
    )


class MemberResponse(BaseModel):
    id: UUID
    business_id: UUID
    user_id: UUID | None
    role: str
    permissions: dict | None
    status: str
    invited_at: datetime | None
    joined_at: datetime | None
    created_at: datetime
    user_email: str | None = None
    user_full_name: str | None = None
    user_avatar_url: str | None = None
    invitation_email: str | None = None

    model_config = {"from_attributes": True}


class MemberListResponse(BaseModel):
    items: list[MemberResponse]
    total: int
