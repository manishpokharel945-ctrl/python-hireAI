"""Content Studio and content calendar API."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import TenantContext, require_permission
from app.schemas.auth import MessageResponse
from app.schemas.content import (
    ApprovalRequest,
    ContentGenerateRequest,
    ContentGenerateResponse,
    ContentPostCreate,
    ContentPostListResponse,
    ContentPostResponse,
    ContentPostUpdate,
    SchedulePostRequest,
)
from app.services.content import ContentService

router = APIRouter()


@router.get("", response_model=ContentPostListResponse)
async def list_posts(
    ctx: Annotated[TenantContext, Depends(require_permission("content.view"))],
    status: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
):
    items = await ContentService(db, ctx).list_posts(status=status)
    return ContentPostListResponse(items=items, total=len(items))


@router.post("", response_model=ContentPostResponse, status_code=201)
async def create_post(
    body: ContentPostCreate,
    ctx: Annotated[TenantContext, Depends(require_permission("content.create"))],
    db: AsyncSession = Depends(get_db),
):
    return await ContentService(db, ctx).create_post(body)


@router.get("/{post_id}", response_model=ContentPostResponse)
async def get_post(
    post_id: UUID,
    ctx: Annotated[TenantContext, Depends(require_permission("content.view"))],
    db: AsyncSession = Depends(get_db),
):
    return await ContentService(db, ctx).get_post(post_id)


@router.patch("/{post_id}", response_model=ContentPostResponse)
async def update_post(
    post_id: UUID,
    body: ContentPostUpdate,
    ctx: Annotated[TenantContext, Depends(require_permission("content.create"))],
    db: AsyncSession = Depends(get_db),
):
    return await ContentService(db, ctx).update_post(post_id, body)


@router.delete("/{post_id}", response_model=MessageResponse)
async def delete_post(
    post_id: UUID,
    ctx: Annotated[TenantContext, Depends(require_permission("content.create"))],
    db: AsyncSession = Depends(get_db),
):
    await ContentService(db, ctx).delete_post(post_id)
    return MessageResponse(message="Content post deleted")


@router.post("/generate", response_model=ContentGenerateResponse)
async def generate_post(
    body: ContentGenerateRequest,
    ctx: Annotated[TenantContext, Depends(require_permission("content.create"))],
    db: AsyncSession = Depends(get_db),
):
    return await ContentService(db, ctx).generate(body)


@router.post("/{post_id}/submit", response_model=ContentPostResponse)
async def submit_post(
    post_id: UUID,
    ctx: Annotated[TenantContext, Depends(require_permission("content.create"))],
    db: AsyncSession = Depends(get_db),
):
    return await ContentService(db, ctx).submit_for_approval(post_id)


@router.post("/{post_id}/approve", response_model=ContentPostResponse)
async def approve_post(
    post_id: UUID,
    ctx: Annotated[TenantContext, Depends(require_permission("content.approve"))],
    db: AsyncSession = Depends(get_db),
):
    return await ContentService(db, ctx).approve_post(post_id)


@router.post("/{post_id}/reject", response_model=ContentPostResponse)
async def reject_post(
    post_id: UUID,
    body: ApprovalRequest,
    ctx: Annotated[TenantContext, Depends(require_permission("content.approve"))],
    db: AsyncSession = Depends(get_db),
):
    return await ContentService(db, ctx).reject_post(post_id, body)


@router.post("/{post_id}/schedule", response_model=ContentPostResponse)
async def schedule_post(
    post_id: UUID,
    body: SchedulePostRequest,
    ctx: Annotated[TenantContext, Depends(require_permission("content.publish"))],
    db: AsyncSession = Depends(get_db),
):
    return await ContentService(db, ctx).schedule_post(post_id, body)
