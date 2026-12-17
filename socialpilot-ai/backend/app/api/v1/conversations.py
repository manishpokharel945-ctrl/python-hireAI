"""Unified Inbox Conversations & Messages API router."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import (
    TenantContext,
    require_any_permission,
    require_permission,
)
from app.integrations.social.base import AttachmentPayload
from app.schemas.ai import ConversationAIToggleRequest
from app.schemas.inbox import (
    AssignConversationRequest,
    ConversationListResponse,
    ConversationSummaryResponse,
    MessageListResponse,
    MessageResponse,
    SendMessageRequest,
    UpdateConversationStatusRequest,
    UpdateCustomerNotesRequest,
)
from app.services.ai_engine import AIEngineService
from app.services.inbox import InboxService

router = APIRouter()

InboxReadDep = Annotated[
    TenantContext,
    Depends(require_any_permission("inbox.view_all", "inbox.view_assigned")),
]


@router.get("", response_model=ConversationListResponse)
async def list_conversations(
    ctx: InboxReadDep,
    cursor: str | None = Query(None),
    limit: int = Query(20, ge=1, le=100),
    status: str | None = Query(None),
    platform: str | None = Query(None),
    social_account_id: UUID | None = Query(None),
    assigned_to: str | None = Query(None),
    unread_only: bool = Query(False),
    date_from: datetime | None = Query(None),
    date_to: datetime | None = Query(None),
    q: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
):
    """List inbox conversations with cursor pagination, filters, and search."""
    service = InboxService(db, ctx)
    return await service.list_conversations(
        cursor=cursor,
        limit=limit,
        status=status,
        platform=platform,
        social_account_id=social_account_id,
        assigned_to=assigned_to,
        unread_only=unread_only,
        date_from=date_from,
        date_to=date_to,
        q=q,
    )


@router.get("/unread-count")
async def get_unread_count(
    ctx: InboxReadDep,
    db: AsyncSession = Depends(get_db),
):
    """Total unread messages visible to the current user."""
    service = InboxService(db, ctx)
    return {"unread_count": await service.unread_count()}


@router.get("/{conversation_id}", response_model=ConversationSummaryResponse)
async def get_conversation(
    conversation_id: UUID,
    ctx: InboxReadDep,
    db: AsyncSession = Depends(get_db),
):
    """Get a single conversation with customer profile & messaging window."""
    service = InboxService(db, ctx)
    return await service.get_conversation(conversation_id)


@router.get("/{conversation_id}/messages", response_model=MessageListResponse)
async def list_messages(
    conversation_id: UUID,
    ctx: InboxReadDep,
    cursor: str | None = Query(None),
    limit: int = Query(30, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    """List messages in a conversation (newest-first cursor pagination)."""
    service = InboxService(db, ctx)
    return await service.list_messages(conversation_id, cursor=cursor, limit=limit)


@router.post("/{conversation_id}/messages", response_model=MessageResponse, status_code=201)
async def send_message(
    conversation_id: UUID,
    body: SendMessageRequest,
    ctx: Annotated[TenantContext, Depends(require_permission("inbox.reply"))],
    db: AsyncSession = Depends(get_db),
):
    """Queue an outbound staff reply and dispatch through the social adapter."""
    service = InboxService(db, ctx)
    atts = [AttachmentPayload(**a.model_dump()) for a in body.attachments]
    return await service.send_staff_reply(
        conversation_id,
        body=body.body,
        attachments=atts,
        client_idempotency_key=body.client_idempotency_key,
    )


@router.post("/{conversation_id}/assign", response_model=ConversationSummaryResponse)
async def assign_conversation(
    conversation_id: UUID,
    body: AssignConversationRequest,
    ctx: Annotated[TenantContext, Depends(require_permission("inbox.assign"))],
    db: AsyncSession = Depends(get_db),
):
    """Assign or unassign a conversation to a business member."""
    service = InboxService(db, ctx)
    return await service.assign_conversation(conversation_id, body.assignee_id)


@router.patch("/{conversation_id}/status", response_model=ConversationSummaryResponse)
async def update_conversation_status(
    conversation_id: UUID,
    body: UpdateConversationStatusRequest,
    ctx: Annotated[TenantContext, Depends(require_permission("inbox.manage"))],
    db: AsyncSession = Depends(get_db),
):
    """Transition conversation status via the enforced state machine."""
    service = InboxService(db, ctx)
    return await service.update_status(conversation_id, body.status)


@router.post("/{conversation_id}/read", response_model=ConversationSummaryResponse)
async def mark_conversation_read(
    conversation_id: UUID,
    ctx: InboxReadDep,
    db: AsyncSession = Depends(get_db),
):
    """Reset unread count for a conversation."""
    service = InboxService(db, ctx)
    return await service.mark_read(conversation_id)


@router.post("/{conversation_id}/notes", response_model=ConversationSummaryResponse)
async def update_customer_notes(
    conversation_id: UUID,
    body: UpdateCustomerNotesRequest,
    ctx: Annotated[TenantContext, Depends(require_any_permission("inbox.reply", "customers.edit"))],
    db: AsyncSession = Depends(get_db),
):
    """Save customer notes from the Unified Inbox right panel."""
    service = InboxService(db, ctx)
    return await service.update_customer_notes(conversation_id, body.notes)


@router.post("/{conversation_id}/ai-toggle")
async def toggle_conversation_ai(
    conversation_id: UUID,
    body: ConversationAIToggleRequest,
    ctx: Annotated[TenantContext, Depends(require_permission("inbox.reply"))],
    db: AsyncSession = Depends(get_db),
):
    """Enable or disable AI handling for a specific conversation."""
    return await AIEngineService(db, ctx).toggle_conversation_ai(
        conversation_id, body.ai_enabled
    )


@router.post("/{conversation_id}/takeover")
async def takeover_conversation(
    conversation_id: UUID,
    ctx: Annotated[TenantContext, Depends(require_permission("inbox.reply"))],
    db: AsyncSession = Depends(get_db),
):
    """Explicitly hand a conversation from AI over to human staff."""
    return await AIEngineService(db, ctx).takeover_conversation(conversation_id)
