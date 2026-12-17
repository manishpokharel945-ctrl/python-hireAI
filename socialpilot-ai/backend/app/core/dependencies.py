"""FastAPI dependencies for authentication, tenant context, and permissions."""

from typing import Annotated
from uuid import UUID

import jwt
from fastapi import Depends, Header, Request
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.core.exceptions import (
    AuthenticationError,
    BusinessAccessDeniedError,
    BusinessNotFoundError,
    InvalidTokenError,
    PermissionDeniedError,
    TenantMismatchError,
    TokenExpiredError,
)
from app.core.security import decode_access_token

settings = get_settings()


async def set_rls_context(
    db: AsyncSession,
    *,
    business_id: UUID | None = None,
    user_id: UUID | None = None,
    invitation_token: str | None = None,
) -> None:
    """Set transaction-local PostgreSQL RLS context variables safely via set_config.

    Silently skips on non-PostgreSQL engines (e.g. SQLite in unit tests).
    """
    dialect = db.bind.dialect.name if db.bind else "postgresql"
    if dialect != "postgresql":
        return

    if business_id is not None:
        await db.execute(
            text("SELECT set_config('app.current_business_id', :bid, true)"),
            {"bid": str(business_id)},
        )
    if user_id is not None:
        await db.execute(
            text("SELECT set_config('app.current_user_id', :uid, true)"),
            {"uid": str(user_id)},
        )
    if invitation_token is not None:
        await db.execute(
            text("SELECT set_config('app.invitation_token', :tok, true)"),
            {"tok": invitation_token},
        )


# --- Data classes for context ---


class CurrentUser:
    """Represents the authenticated user for the current request."""

    def __init__(
        self,
        id: UUID,
        email: str,
        full_name: str,
        is_platform_admin: bool,
        is_active: bool,
    ):
        self.id = id
        self.email = email
        self.full_name = full_name
        self.is_platform_admin = is_platform_admin
        self.is_active = is_active


class TenantContext:
    """Encapsulates the tenant scope for the current request."""

    def __init__(
        self,
        user_id: UUID,
        business_id: UUID,
        role: str,
        permissions: list[str],
    ):
        self.user_id = user_id
        self.business_id = business_id
        self.role = role
        self.permissions = permissions

    def has_permission(self, permission: str) -> bool:
        """Check if this context includes the given permission."""
        return permission in self.permissions


# --- Default permission sets ---

OWNER_PERMISSIONS: list[str] = [
    "business.view", "business.edit", "business.delete",
    "team.view", "team.manage", "team.manage_permissions",
    "accounts.view", "accounts.connect", "accounts.manage",
    "inbox.view_all", "inbox.view_assigned", "inbox.reply", "inbox.assign", "inbox.manage",
    "ai.view", "ai.configure", "ai.pause", "ai.manage_rules",
    "content.view", "content.create", "content.edit", "content.approve", "content.publish", "content.delete",
    "customers.view", "customers.edit",
    "leads.view", "leads.manage", "leads.assign",
    "analytics.view", "analytics.export",
    "knowledge.view", "knowledge.manage",
    "billing.view", "billing.manage",
    "products.view", "products.manage",
]

DEFAULT_STAFF_PERMISSIONS: list[str] = [
    "business.view",
    "team.view",
    "accounts.view",
    "inbox.view_assigned", "inbox.reply",
    "ai.view",
    "content.view", "content.create", "content.edit",
    "customers.view",
    "leads.view",
    "analytics.view",
    "knowledge.view",
    "products.view",
]


def resolve_permissions(role: str, custom_permissions: dict | None = None) -> list[str]:
    """Resolve the effective permissions for a role with optional overrides."""
    if role == "owner":
        return list(OWNER_PERMISSIONS)

    perms = set(DEFAULT_STAFF_PERMISSIONS)
    if custom_permissions:
        granted = custom_permissions.get("granted", [])
        revoked = custom_permissions.get("revoked", [])
        perms.update(granted)
        perms -= set(revoked)

    return sorted(perms)


# --- FastAPI dependencies ---


async def get_current_user(
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> CurrentUser:
    """Extract and validate the JWT from the Authorization header, return current user."""
    auth_header = request.headers.get("Authorization")
    if not auth_header or not auth_header.startswith("Bearer "):
        raise AuthenticationError()

    token = auth_header.removeprefix("Bearer ").strip()
    if not token:
        raise AuthenticationError()

    try:
        payload = decode_access_token(token)
    except jwt.ExpiredSignatureError:
        raise TokenExpiredError()
    except jwt.PyJWTError:
        raise InvalidTokenError()

    user_id = payload.get("sub")
    if not user_id:
        raise InvalidTokenError()

    try:
        user_uuid = UUID(user_id)
    except ValueError:
        raise InvalidTokenError()

    from app.models.user import User

    result = await db.execute(select(User).where(User.id == user_uuid))
    user = result.scalar_one_or_none()

    if user is None:
        raise InvalidTokenError("User no longer exists")
    if not user.is_active:
        raise AuthenticationError("Account is deactivated")

    await set_rls_context(db, user_id=user.id)

    return CurrentUser(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        is_platform_admin=user.is_platform_admin,
        is_active=user.is_active,
    )


async def get_optional_current_user(
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> CurrentUser | None:
    """Return CurrentUser if a valid Bearer token is present, otherwise None."""
    auth_header = request.headers.get("Authorization")
    if not auth_header or not auth_header.startswith("Bearer "):
        return None
    return await get_current_user(request=request, db=db)


async def get_tenant_context(
    request: Request,
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
    x_business_id: str | None = Header(None, alias="X-Business-ID"),
) -> TenantContext:
    """Resolve the active business from path or X-Business-ID header and verify membership.

    If both path `business_id` and `X-Business-ID` header are supplied and differ,
    raises TenantMismatchError to prevent cross-tenant IDOR.
    """
    path_business_id = request.path_params.get("business_id")

    if path_business_id and x_business_id and path_business_id != x_business_id:
        raise TenantMismatchError()

    raw_business_id = path_business_id or x_business_id
    if not raw_business_id:
        raise BusinessNotFoundError()

    try:
        business_id = UUID(str(raw_business_id))
    except ValueError:
        raise BusinessNotFoundError()

    from app.models.business import Business, BusinessMember

    result = await db.execute(
        select(Business).where(
            Business.id == business_id,
            Business.deleted_at.is_(None),
        )
    )
    business = result.scalar_one_or_none()
    if business is None:
        raise BusinessNotFoundError()

    result = await db.execute(
        select(BusinessMember).where(
            BusinessMember.business_id == business_id,
            BusinessMember.user_id == current_user.id,
            BusinessMember.status == "active",
        )
    )
    member = result.scalar_one_or_none()
    if member is None:
        raise BusinessAccessDeniedError()

    permissions = resolve_permissions(member.role, member.permissions)

    # Set RLS context variables for defense-in-depth
    await set_rls_context(db, business_id=business_id, user_id=current_user.id)

    return TenantContext(
        user_id=current_user.id,
        business_id=business_id,
        role=member.role,
        permissions=permissions,
    )


def require_permission(permission: str):
    """Return a FastAPI dependency that checks for a specific permission."""

    async def _check_permission(
        ctx: Annotated[TenantContext, Depends(get_tenant_context)],
    ) -> TenantContext:
        if not ctx.has_permission(permission):
            raise PermissionDeniedError(permission)
        return ctx

    return _check_permission


def require_any_permission(*permissions: str):
    """Return a FastAPI dependency that succeeds if the user holds any listed permission."""

    async def _check_any_permission(
        ctx: Annotated[TenantContext, Depends(get_tenant_context)],
    ) -> TenantContext:
        if not any(ctx.has_permission(p) for p in permissions):
            raise PermissionDeniedError(" or ".join(permissions))
        return ctx

    return _check_any_permission


def require_platform_admin(
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
) -> CurrentUser:
    """Dependency that requires the user to be a platform administrator."""
    if not current_user.is_platform_admin:
        raise PermissionDeniedError("platform_admin")
    return current_user
