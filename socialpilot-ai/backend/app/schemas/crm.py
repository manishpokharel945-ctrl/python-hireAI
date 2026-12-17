from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field


class CustomerUpdate(BaseModel):
    display_name: str | None = Field(None, max_length=255)
    phone: str | None = Field(None, max_length=30)
    email: str | None = Field(None, max_length=255)
    communication_preferences: dict[str, Any] | None = None


class CustomerNoteResponse(BaseModel):
    id: UUID
    author_id: UUID | None
    note: str
    created_at: datetime


class CustomerResponse(BaseModel):
    id: UUID
    business_id: UUID
    platform: str | None
    platform_user_id: str | None
    display_name: str | None
    profile_picture_url: str | None
    phone: str | None
    email: str | None
    communication_preferences: dict[str, Any] | None
    first_seen_at: datetime | None
    last_interaction_at: datetime | None
    created_at: datetime
    updated_at: datetime
    notes_history: list[CustomerNoteResponse] = Field(default_factory=list)
    conversation_count: int = 0
    message_count: int = 0


class CustomerListResponse(BaseModel):
    items: list[CustomerResponse]
    total: int


class CustomerNoteCreate(BaseModel):
    note: str = Field(..., min_length=1, max_length=5000)


class CustomerMergeRequest(BaseModel):
    primary_customer_id: UUID
    duplicate_customer_ids: list[UUID] = Field(..., min_length=1, max_length=20)


class LeadCreate(BaseModel):
    customer_id: UUID | None = None
    conversation_id: UUID | None = None
    source: str | None = Field(None, max_length=50)
    interested_product_id: UUID | None = None
    interest_text: str | None = None
    purchase_intent_score: float | None = Field(None, ge=0, le=1)
    status: str = "new"
    assigned_to: UUID | None = None
    follow_up_at: datetime | None = None
    notes: str | None = None


class LeadUpdate(BaseModel):
    source: str | None = Field(None, max_length=50)
    interested_product_id: UUID | None = None
    interest_text: str | None = None
    purchase_intent_score: float | None = Field(None, ge=0, le=1)
    status: str | None = None
    assigned_to: UUID | None = None
    follow_up_at: datetime | None = None
    notes: str | None = None


class LeadResponse(BaseModel):
    id: UUID
    business_id: UUID
    customer_id: UUID | None
    conversation_id: UUID | None
    source: str | None
    interested_product_id: UUID | None
    interest_text: str | None
    purchase_intent_score: float | None
    status: str
    assigned_to: UUID | None
    follow_up_at: datetime | None
    notes: str | None
    lost_reason: str | None
    converted_value: float | None
    created_by_type: str
    ai_confidence: float | None
    trigger_message_id: UUID | None
    dismissed_at: datetime | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class LeadListResponse(BaseModel):
    items: list[LeadResponse]
    total: int


class LeadConvertRequest(BaseModel):
    verified_value: float | None = Field(None, ge=0)


class LeadLostRequest(BaseModel):
    reason: str = Field(..., pattern="^(price|no_response|competitor|other)$")
    notes: str | None = Field(None, max_length=2000)


class LeadSuggestionRequest(BaseModel):
    customer_id: UUID
    conversation_id: UUID
    source: str = "platform"
    interested_product_id: UUID | None = None
    interest_text: str | None = None
    purchase_intent_score: float = Field(..., ge=0, le=1)
    trigger_message_id: UUID | None = None
