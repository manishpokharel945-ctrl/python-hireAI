"""Pydantic schemas for social integrations & accounts (no secrets exposed)."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field


class MetaConnectResponse(BaseModel):
    authorization_url: str
    state: str


class DiscoveredAccountItem(BaseModel):
    platform: str
    platform_account_id: str
    display_name: str
    username: str | None = None
    profile_picture_url: str | None = None
    linked_instagram: dict[str, Any] | None = None
    warning: str | None = None
    already_connected_elsewhere: bool = False


class MetaCallbackResponse(BaseModel):
    selection_token: str
    granted_scopes: list[str]
    missing_scopes: list[str]
    accounts: list[DiscoveredAccountItem]


class SelectAccountChoice(BaseModel):
    platform: str = Field(..., pattern="^(facebook|instagram)$")
    platform_account_id: str


class SelectMetaAccountsRequest(BaseModel):
    selection_token: str
    accounts: list[SelectAccountChoice] = Field(..., min_length=1)


class MockConnectRequest(BaseModel):
    display_name: str = Field(default="Dev Store Page", min_length=1, max_length=120)
    username: str = Field(default="dev_store", min_length=1, max_length=80)


class MockInboundMessageRequest(BaseModel):
    social_account_id: UUID
    sender_id: str = Field(default="mock_customer_001", min_length=1)
    sender_name: str = Field(default="Sita Rai (Mock)", min_length=1)
    body: str = Field(..., min_length=1, max_length=4000)
    is_echo: bool = False


class SocialAccountResponse(BaseModel):
    """Public social account view — NEVER includes access/refresh tokens."""

    id: UUID
    business_id: UUID
    platform: str
    platform_account_id: str
    display_name: str | None
    username: str | None
    profile_picture_url: str | None
    token_expires_at: datetime | None
    scopes_granted: list[str]
    missing_scopes: list[str]
    status: str
    last_error: str | None
    last_synced_at: datetime | None
    capabilities: dict[str, Any]
    is_mock: bool = False
    created_at: datetime
    updated_at: datetime


class SocialAccountListResponse(BaseModel):
    items: list[SocialAccountResponse]
    total: int
    available_platforms: list[dict[str, Any]]
