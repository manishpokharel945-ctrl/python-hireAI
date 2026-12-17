"""Social Accounts API router."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import TenantContext, require_permission
from app.schemas.auth import MessageResponse
from app.schemas.social import (
    MetaConnectResponse,
    SocialAccountListResponse,
    SocialAccountResponse,
)
from app.services.social import SocialService

router = APIRouter()


@router.get("", response_model=SocialAccountListResponse)
async def list_social_accounts(
    ctx: Annotated[TenantContext, Depends(require_permission("accounts.view"))],
    db: AsyncSession = Depends(get_db),
):
    """List connected social accounts and platform capabilities (never exposes tokens)."""
    service = SocialService(db, ctx)
    items, catalog = await service.list_accounts()
    return SocialAccountListResponse(
        items=items,
        total=len(items),
        available_platforms=catalog,
    )


@router.post("/{account_id}/check", response_model=SocialAccountResponse)
async def check_social_account(
    account_id: UUID,
    ctx: Annotated[TenantContext, Depends(require_permission("accounts.view"))],
    db: AsyncSession = Depends(get_db),
):
    """Run a live health check on a social account."""
    service = SocialService(db, ctx)
    return await service.check_account(account_id)


@router.post("/{account_id}/reconnect", response_model=MetaConnectResponse)
async def reconnect_social_account(
    account_id: UUID,
    ctx: Annotated[TenantContext, Depends(require_permission("accounts.connect"))],
    db: AsyncSession = Depends(get_db),
):
    """Start an OAuth reconnection flow for an existing account."""
    service = SocialService(db, ctx)
    from app.repositories import SocialAccountRepository
    from app.core.exceptions import NotFoundError
    acc = await SocialAccountRepository(db, ctx).get_by_id(account_id)
    if not acc:
        raise NotFoundError("SocialAccount", str(account_id))
    return await service.initiate_meta_connect(platform=acc.platform)


@router.delete("/{account_id}", response_model=MessageResponse)
async def disconnect_social_account(
    account_id: UUID,
    ctx: Annotated[TenantContext, Depends(require_permission("accounts.connect"))],
    db: AsyncSession = Depends(get_db),
):
    """Disconnect a social account, wipe tokens, and retain historical conversations."""
    service = SocialService(db, ctx)
    await service.disconnect_account(account_id)
    return MessageResponse(message="Social account disconnected")
