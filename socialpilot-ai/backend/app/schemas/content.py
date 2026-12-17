"""Pydantic schemas for the Content Studio and Calendar."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field


class ContentPostCreate(BaseModel):
    title: str | None = Field(None, max_length=500)
    caption: str = Field(..., min_length=1, max_length=10000)
    hashtags: list[str] = Field(default_factory=list)
    media: list[dict[str, Any]] = Field(default_factory=list)
    target_platforms: list[str] = Field(default_factory=list)
    content_type: str = Field(default="feed", max_length=30)
    language: str = Field(default="en", max_length=10)
    tone: str | None = Field(None, max_length=30)
    objective: str | None = Field(None, max_length=100)


class ContentPostUpdate(BaseModel):
    title: str | None = Field(None, max_length=500)
    caption: str | None = Field(None, min_length=1, max_length=10000)
    hashtags: list[str] | None = None
    media: list[dict[str, Any]] | None = None
    target_platforms: list[str] | None = None
    content_type: str | None = Field(None, max_length=30)
    language: str | None = Field(None, max_length=10)
    tone: str | None = Field(None, max_length=30)
    objective: str | None = Field(None, max_length=100)


class ScheduledPostResponse(BaseModel):
    id: UUID
    content_post_id: UUID
    social_account_id: UUID
    scheduled_for: datetime
    status: str
    attempts: int
    next_retry_at: datetime | None
    platform_post_id: str | None
    published_at: datetime | None
    last_error: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class ContentPostResponse(BaseModel):
    id: UUID
    business_id: UUID
    created_by: UUID | None
    title: str | None
    caption: str | None
    hashtags: list[str] | None
    media: list[dict[str, Any]] | None
    target_platforms: list[str] | None
    content_type: str | None
    language: str | None
    tone: str | None
    objective: str | None
    status: str
    approved_by: UUID | None
    approved_at: datetime | None
    ai_generated: bool
    generation_metadata: dict[str, Any] | None
    created_at: datetime
    updated_at: datetime
    schedules: list[ScheduledPostResponse] = Field(default_factory=list)

    model_config = {"from_attributes": True}


class ContentPostListResponse(BaseModel):
    items: list[ContentPostResponse]
    total: int


class ContentGenerateRequest(BaseModel):
    brief: str = Field(..., min_length=1, max_length=3000)
    platform: str = Field(default="facebook", max_length=30)
    language: Literal["en", "ne", "mixed"] = "en"
    tone: str = Field(default="friendly", max_length=30)
    objective: str | None = Field(None, max_length=100)


class ContentGenerateResponse(BaseModel):
    title: str
    caption: str
    hashtags: list[str]


class SchedulePostRequest(BaseModel):
    social_account_ids: list[UUID] = Field(..., min_length=1, max_length=20)
    scheduled_for: datetime


class ApprovalRequest(BaseModel):
    reason: str | None = Field(None, max_length=500)
