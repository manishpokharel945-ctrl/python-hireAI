"""Development/Test-only MockAdapter.

STRICT RULE: Must NEVER be registered or callable in production.
"""

import uuid
from datetime import datetime, timezone
from typing import Any

from app.core.config import get_settings
from app.core.exceptions import NotImplementedForPlatformError
from app.integrations.social.base import (
    AttachmentPayload,
    ConnectableAccount,
    ConnectionHealthResult,
    InboundMessageEvent,
    MessagingWindowStatus,
    NormalizedWebhookEvent,
    OAuthTokenResult,
    PlatformCapabilities,
    SendMessageResult,
    SocialPlatformAdapter,
    compute_window_status,
)


class MockAdapter(SocialPlatformAdapter):
    """Simulated social adapter strictly for local dev & automated tests."""

    platform_key = "mock"
    required_scopes = ["mock_messaging", "mock_profile"]

    def __init__(self) -> None:
        settings = get_settings()
        if settings.is_production or not settings.enable_mock_social_adapter:
            raise RuntimeError(
                "MockAdapter cannot be instantiated in production or when disabled"
            )

    def capabilities(self) -> PlatformCapabilities:
        return PlatformCapabilities(
            can_receive_messages=True,
            can_send_messages=True,
            supports_attachments=True,
            supported_attachment_types=["image", "file"],
            max_attachment_size_mb=10,
            can_publish_image=False,
            can_publish_video=False,
            can_publish_carousel=False,
            supports_scheduling_natively=False,
            provides_insights=False,
            messaging_window_hours=24,
        )

    async def get_authorization_url(
        self, state: str, redirect_uri: str, scopes: list[str] | None = None
    ) -> str:
        return f"{redirect_uri}?code=mock-code&state={state}"

    async def exchange_code_for_token(
        self, code: str, redirect_uri: str
    ) -> OAuthTokenResult:
        return OAuthTokenResult(
            access_token=f"mock_token_{uuid.uuid4().hex}",
            expires_in=86400 * 60,
            scopes=self.required_scopes,
        )

    async def list_connectable_accounts(
        self, user_token: str
    ) -> list[ConnectableAccount]:
        return [
            ConnectableAccount(
                platform="mock",
                platform_account_id=f"mock_page_{uuid.uuid4().hex[:8]}",
                display_name="[MOCK] Dev Store Page",
                username="mock_dev_store",
                access_token=user_token,
                scopes=self.required_scopes,
                is_mock=True,
            )
        ]

    async def refresh_or_extend_token(self, account: Any) -> OAuthTokenResult | None:
        return OAuthTokenResult(
            access_token=f"mock_refreshed_{uuid.uuid4().hex}",
            expires_in=86400 * 60,
            scopes=self.required_scopes,
        )

    async def check_connection_status(self, account: Any) -> ConnectionHealthResult:
        return ConnectionHealthResult(
            status="connected",
            granted_scopes=self.required_scopes,
            missing_scopes=[],
        )

    def verify_webhook_signature(
        self, headers: dict[str, str], raw_body: bytes
    ) -> bool:
        return True

    def parse_webhook_event(
        self, payload: dict[str, Any]
    ) -> list[NormalizedWebhookEvent]:
        return [
            InboundMessageEvent(
                platform="mock",
                platform_account_id=str(payload["platform_account_id"]),
                sender_id=str(payload.get("sender_id", "mock_customer_1")),
                recipient_id=str(payload["platform_account_id"]),
                platform_message_id=str(
                    payload.get("platform_message_id", f"mock_mid_{uuid.uuid4().hex[:12]}")
                ),
                content_type=str(payload.get("content_type", "text")),
                body=payload.get("body"),
                attachments=payload.get("attachments", []),
                timestamp=datetime.now(timezone.utc),
                is_echo=bool(payload.get("is_echo", False)),
            )
        ]

    async def fetch_conversation_history(
        self, account: Any, since: datetime | None = None
    ) -> list[dict[str, Any]]:
        return []

    async def send_message(
        self,
        account: Any,
        recipient_id: str,
        content: str | None,
        attachments: list[AttachmentPayload] | None = None,
    ) -> SendMessageResult:
        if content and "[SIMULATE_FAIL]" in content:
            return SendMessageResult(
                success=False,
                failure_reason="Simulated platform delivery error",
                retryable=False,
            )
        return SendMessageResult(
            success=True,
            platform_message_id=f"mock_sent_{uuid.uuid4().hex[:12]}",
        )

    def get_messaging_window(self, conversation: Any) -> MessagingWindowStatus:
        return compute_window_status(
            getattr(conversation, "last_inbound_at", None),
            getattr(conversation, "messaging_window_type", None) or "standard_24h",
            getattr(conversation, "messaging_window_expires_at", None),
        )

    async def publish_post(self, account: Any, post: Any) -> str:
        caption = getattr(post, "caption", "") or ""
        title = getattr(post, "title", None)
        text = f"{title}\n{caption}".strip() if title else caption
        if "[SIMULATE_FAIL]" in text:
            raise RuntimeError("Simulated publishing failure")
        return f"mock_post_{uuid.uuid4().hex[:12]}"

    async def fetch_insights(self, account: Any, period: str) -> dict[str, Any]:
        raise NotImplementedForPlatformError("mock", "insights")

    async def disconnect(self, account: Any) -> bool:
        return True
