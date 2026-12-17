"""Pydantic schemas for Unified Inbox conversations, messages, and SSE."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field


class CustomerSummary(BaseModel):
    id: UUID
    platform: str | None
    platform_user_id: str | None
    display_name: str | None
    profile_picture_url: str | None
    phone: str | None
    email: str | None
    notes: str | None
    first_seen_at: datetime | None
    last_interaction_at: datetime | None

    model_config = {"from_attributes": True}


class MessagingWindowSchema(BaseModel):
    is_open: bool
    expires_at: datetime | None = None
    window_type: str = "standard_24h"
    reason: str | None = None


class ConversationSummaryResponse(BaseModel):
    id: UUID
    business_id: UUID
    social_account_id: UUID | None
    platform: str | None = None
    account_display_name: str | None = None
    is_mock: bool = False
    customer: CustomerSummary | None = None
    status: str
    assigned_to: UUID | None
    assignee_name: str | None = None
    last_message_at: datetime | None
    last_inbound_at: datetime | None
    last_outbound_at: datetime | None
    last_message_preview: str | None = None
    unread_count: int
    ai_enabled: bool
    ai_unavailable_flag: bool = False
    ai_status_note: str | None = None
    consecutive_ai_replies: int = 0
    summary: str | None = None
    messaging_window: MessagingWindowSchema
    capabilities: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime


class ConversationListResponse(BaseModel):
    items: list[ConversationSummaryResponse]
    next_cursor: str | None
    has_more: bool


class AttachmentInput(BaseModel):
    type: str = Field(..., pattern="^(image|video|audio|file)$")
    url: str = Field(..., min_length=1, max_length=2000)
    mime_type: str | None = None
    size_bytes: int | None = None
    filename: str | None = None


class SendMessageRequest(BaseModel):
    body: str | None = Field(None, max_length=4000)
    attachments: list[AttachmentInput] = Field(default_factory=list)
    client_idempotency_key: str = Field(..., min_length=8, max_length=128)


class MessageResponse(BaseModel):
    id: UUID
    business_id: UUID
    conversation_id: UUID
    social_account_id: UUID | None
    direction: str
    sender_type: str
    sender_user_id: UUID | None
    sender_name: str | None = None
    platform_message_id: str | None
    client_idempotency_key: str | None
    content_type: str
    body: str | None
    attachments: list[dict[str, Any]] | dict[str, Any] | None = None
    delivery_status: str
    failure_reason: str | None
    detected_language: str | None = None
    metadata_: dict[str, Any] | None = Field(default=None, alias="metadata")
    platform_timestamp: datetime | None
    created_at: datetime

    model_config = {"from_attributes": True, "populate_by_name": True}


class MessageListResponse(BaseModel):
    items: list[MessageResponse]
    next_cursor: str | None
    has_more: bool


class AssignConversationRequest(BaseModel):
    assignee_id: UUID | None = None


class UpdateConversationStatusRequest(BaseModel):
    status: str = Field(
        ...,
        pattern="^(new|open|ai_handling|waiting_for_customer|waiting_for_staff|resolved)$",
    )


class UpdateCustomerNotesRequest(BaseModel):
    notes: str = Field(..., max_length=5000)


class SSETicketResponse(BaseModel):
    ticket: str
    expires_in: int
