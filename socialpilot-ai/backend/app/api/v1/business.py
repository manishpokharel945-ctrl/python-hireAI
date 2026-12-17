"""Business API router — workspace CRUD and active workspace switching."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import (
    CurrentUser,
    TenantContext,
    get_current_user,
    require_permission,
)
from app.schemas.auth import MessageResponse
from app.schemas.business import (
    BUSINESS_CATEGORIES,
    BusinessCategoriesResponse,
    BusinessListResponse,
    BusinessResponse,
    BusinessSwitchResponse,
    CreateBusinessRequest,
    MembershipSummary,
    UpdateBusinessRequest,
)
from app.services.business import BusinessService

router = APIRouter()


@router.post("", response_model=BusinessResponse, status_code=201)
async def create_business(
    request: Request,
    body: CreateBusinessRequest,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Create a new business workspace."""
    service = BusinessService(db)
    return await service.create_business(
        current_user.id,
        body,
        ip=request.client.host if request.client else None,
    )


@router.get("", response_model=BusinessListResponse)
async def list_businesses(
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List all businesses the current user belongs to."""
    service = BusinessService(db)
    businesses = await service.list_user_businesses(current_user.id)
    return BusinessListResponse(items=businesses, total=len(businesses))


@router.get("/categories", response_model=BusinessCategoriesResponse)
async def get_categories():
    """Get the list of available business categories."""
    return BusinessCategoriesResponse(categories=BUSINESS_CATEGORIES)


@router.post("/{business_id}/switch", response_model=BusinessSwitchResponse)
async def switch_business(
    request: Request,
    business_id: UUID,
    ctx: Annotated[TenantContext, Depends(require_permission("business.view"))],
    db: AsyncSession = Depends(get_db),
):
    """Switch active business workspace and return business + resolved permissions."""
    service = BusinessService(db)
    business, member, permissions = await service.switch_business(
        ctx.business_id,
        ctx.user_id,
        ip=request.client.host if request.client else None,
    )
    return BusinessSwitchResponse(
        business=BusinessResponse.model_validate(business),
        membership=MembershipSummary(
            id=member.id,
            business_id=member.business_id,
            user_id=member.user_id,  # type: ignore[arg-type]
            role=member.role,
            status=member.status,
            permissions=permissions,
            custom_permissions=member.permissions,
        ),
    )


@router.get("/{business_id}", response_model=BusinessResponse)
async def get_business(
    business_id: UUID,
    ctx: Annotated[TenantContext, Depends(require_permission("business.view"))],
    db: AsyncSession = Depends(get_db),
):
    """Get a single business by ID."""
    service = BusinessService(db)
    return await service.get_business(ctx.business_id)


@router.patch("/{business_id}", response_model=BusinessResponse)
async def update_business(
    request: Request,
    business_id: UUID,
    body: UpdateBusinessRequest,
    ctx: Annotated[TenantContext, Depends(require_permission("business.edit"))],
    db: AsyncSession = Depends(get_db),
):
    """Update business profile."""
    service = BusinessService(db)
    return await service.update_business(
        ctx.business_id,
        ctx.user_id,
        body,
        ip=request.client.host if request.client else None,
    )


@router.delete("/{business_id}", response_model=MessageResponse)
async def delete_business(
    request: Request,
    business_id: UUID,
    ctx: Annotated[TenantContext, Depends(require_permission("business.delete"))],
    db: AsyncSession = Depends(get_db),
):
    """Soft-delete a business (owner only)."""
    service = BusinessService(db)
    await service.soft_delete_business(
        ctx.business_id,
        ctx.user_id,
        ip=request.client.host if request.client else None,
    )
    return MessageResponse(message="Business has been deleted")
