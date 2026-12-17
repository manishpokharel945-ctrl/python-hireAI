"""Platform-neutral social integration interface and normalized schemas."""

from abc import ABC, abstractmethod
from datetime import datetime, timedelta, timezone
from typing import Any

from pydantic import BaseModel, Field


class PlatformCapabilities(BaseModel):
    can_receive_messages: bool = False
    can_send_messages: bool = False
    supports_attachments: bool = False
    supported_attachment_types: list[str] = Field(default_factory=list)
    max_attachment_size_mb: int = 0
    can_publish_image: bool = False
    can_publish_video: bool = False
    can_publish_carousel: bool = False
    supports_scheduling_natively: bool = False
    provides_insights: bool = False
    messaging_window_hours: int | None = 24
    coming_soon: bool = False


class OAuthTokenResult(BaseModel):
    access_token: str
    refresh_token: str | None = None
    expires_in: int | None = None
    token_type: str = "bearer"
    scopes: list[str] = Field(default_factory=list)


class LinkedInstagramAccount(BaseModel):
    platform_account_id: str
    display_name: str
    username: str | None = None
    profile_picture_url: str | None = None


class ConnectableAccount(BaseModel):
    platform: str
    platform_account_id: str
    display_name: str
    username: str | None = None
    profile_picture_url: str | None = None
    access_token: str
    scopes: list[str] = Field(default_factory=list)
    linked_instagram: LinkedInstagramAccount | None = None
    is_mock: bool = False
    warning: str | None = None


class ConnectionHealthResult(BaseModel):
    status: str  # connected | expired | revoked | error
    granted_scopes: list[str] = Field(default_factory=list)
    missing_scopes: list[str] = Field(default_factory=list)
    error: str | None = None


class MessagingWindowStatus(BaseModel):
    is_open: bool
    expires_at: datetime | None = None
    window_type: str = "standard_24h"
    reason: str | None = None


class SendMessageResult(BaseModel):
    success: bool
    platform_message_id: str | None = None
    failure_reason: str | None = None
    retryable: bool = False


class AttachmentPayload(BaseModel):
    type: str  # image | video | audio | file
    url: str
    mime_type: str | None = None
    size_bytes: int | None = None
    filename: str | None = None


# --- Normalized Webhook Events ---


class InboundMessageEvent(BaseModel):
    event_type: str = "inbound_message"
    platform: str
    platform_account_id: str
    sender_id: str
    recipient_id: str
    platform_message_id: str
    content_type: str = "text"
    body: str | None = None
    attachments: list[dict[str, Any]] = Field(default_factory=list)
    timestamp: datetime
    is_echo: bool = False
    is_ad_referral: bool = False


class DeliveryStatusEvent(BaseModel):
    event_type: str = "delivery_status"
    platform: str
    platform_account_id: str
    platform_message_ids: list[str] = Field(default_factory=list)
    status: str = "delivered"
    timestamp: datetime


class ReadReceiptEvent(BaseModel):
    event_type: str = "read_receipt"
    platform: str
    platform_account_id: str
    reader_id: str
    watermark_timestamp: datetime


class AccountRevokedEvent(BaseModel):
    event_type: str = "account_revoked"
    platform: str
    platform_account_id: str
    reason: str = "Permissions revoked or app disconnected"


NormalizedWebhookEvent = (
    InboundMessageEvent | DeliveryStatusEvent | ReadReceiptEvent | AccountRevokedEvent
)


class SocialPlatformAdapter(ABC):
    """Abstract base class for all social platform integrations."""

    platform_key: str
    required_scopes: list[str] = []

    @abstractmethod
    def capabilities(self) -> PlatformCapabilities:
        """Return explicit capabilities supported by this platform."""
        ...

    @abstractmethod
    async def get_authorization_url(
        self, state: str, redirect_uri: str, scopes: list[str] | None = None
    ) -> str:
        """Build the OAuth authorization URL."""
        ...

    @abstractmethod
    async def exchange_code_for_token(
        self, code: str, redirect_uri: str
    ) -> OAuthTokenResult:
        """Exchange OAuth authorization code for an access token."""
        ...

    @abstractmethod
    async def list_connectable_accounts(
        self, user_token: str
    ) -> list[ConnectableAccount]:
        """List Pages/accounts the user can connect."""
        ...

    @abstractmethod
    async def refresh_or_extend_token(
        self, account: Any
    ) -> OAuthTokenResult | None:
        """Refresh or extend a stored access token if supported."""
        ...

    @abstractmethod
    async def check_connection_status(
        self, account: Any
    ) -> ConnectionHealthResult:
        """Validate token and permissions live against the platform."""
        ...

    @abstractmethod
    def verify_webhook_signature(
        self, headers: dict[str, str], raw_body: bytes
    ) -> bool:
        """Verify cryptographic webhook signature."""
        ...

    @abstractmethod
    def parse_webhook_event(
        self, payload: dict[str, Any]
    ) -> list[NormalizedWebhookEvent]:
        """Normalize raw webhook payload into typed internal events."""
        ...

    @abstractmethod
    async def fetch_conversation_history(
        self, account: Any, since: datetime | None = None
    ) -> list[dict[str, Any]]:
        """Fetch recent conversation history where supported."""
        ...

    @abstractmethod
    async def send_message(
        self,
        account: Any,
        recipient_id: str,
        content: str | None,
        attachments: list[AttachmentPayload] | None = None,
    ) -> SendMessageResult:
        """Send an outbound reply to a customer."""
        ...

    @abstractmethod
    def get_messaging_window(self, conversation: Any) -> MessagingWindowStatus:
        """Determine whether free-form replies are allowed for this conversation."""
        ...

    @abstractmethod
    async def publish_post(self, account: Any, post: Any) -> str:
        """Declare post publishing (implemented in Part 3)."""
        ...

    @abstractmethod
    async def fetch_insights(self, account: Any, period: str) -> dict[str, Any]:
        """Declare insights fetching (implemented in Part 4)."""
        ...

    @abstractmethod
    async def disconnect(self, account: Any) -> bool:
        """Unsubscribe webhooks and revoke platform connection where supported."""
        ...


def compute_window_status(
    last_inbound_at: datetime | None,
    window_type: str = "standard_24h",
    explicit_expires_at: datetime | None = None,
) -> MessagingWindowStatus:
    """Shared helper to compute Meta/social messaging window state."""
    if last_inbound_at is None and explicit_expires_at is None:
        return MessagingWindowStatus(
            is_open=False,
            expires_at=None,
            window_type="closed",
            reason="Customer has not sent an inbound message yet.",
        )

    now = datetime.now(timezone.utc)
    if explicit_expires_at is not None:
        expires_at = (
            explicit_expires_at
            if explicit_expires_at.tzinfo
            else explicit_expires_at.replace(tzinfo=timezone.utc)
        )
    else:
        inbound = (
            last_inbound_at
            if last_inbound_at.tzinfo  # type: ignore[union-attr]
            else last_inbound_at.replace(tzinfo=timezone.utc)  # type: ignore[union-attr]
        )
        hours = 168 if window_type == "ad_7d" else 24
        expires_at = inbound + timedelta(hours=hours)

    if now <= expires_at:
        return MessagingWindowStatus(
            is_open=True,
            expires_at=expires_at,
            window_type=window_type,
        )

    return MessagingWindowStatus(
        is_open=False,
        expires_at=expires_at,
        window_type="closed",
        reason="The 24-hour customer messaging window has expired. Free-form replies are blocked until the customer messages again.",
    )
