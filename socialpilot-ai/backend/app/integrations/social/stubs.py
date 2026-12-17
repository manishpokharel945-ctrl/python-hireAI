"""Coming-soon platform adapter stubs (WhatsApp, TikTok, LinkedIn)."""

from datetime import datetime
from typing import Any

from app.core.exceptions import NotImplementedForPlatformError
from app.integrations.social.base import (
    AttachmentPayload,
    ConnectableAccount,
    ConnectionHealthResult,
    MessagingWindowStatus,
    NormalizedWebhookEvent,
    OAuthTokenResult,
    PlatformCapabilities,
    SendMessageResult,
    SocialPlatformAdapter,
)


class ComingSoonStubAdapter(SocialPlatformAdapter):
    """Base stub for platforms scheduled in later releases."""

    platform_key = "stub"

    def capabilities(self) -> PlatformCapabilities:
        return PlatformCapabilities(
            can_receive_messages=False,
            can_send_messages=False,
            supports_attachments=False,
            coming_soon=True,
            messaging_window_hours=None,
        )

    async def get_authorization_url(
        self, state: str, redirect_uri: str, scopes: list[str] | None = None
    ) -> str:
        raise NotImplementedForPlatformError(self.platform_key, "OAuth")

    async def exchange_code_for_token(
        self, code: str, redirect_uri: str
    ) -> OAuthTokenResult:
        raise NotImplementedForPlatformError(self.platform_key, "OAuth")

    async def list_connectable_accounts(
        self, user_token: str
    ) -> list[ConnectableAccount]:
        raise NotImplementedForPlatformError(self.platform_key, "account listing")

    async def refresh_or_extend_token(self, account: Any) -> OAuthTokenResult | None:
        raise NotImplementedForPlatformError(self.platform_key, "token refresh")

    async def check_connection_status(self, account: Any) -> ConnectionHealthResult:
        raise NotImplementedForPlatformError(self.platform_key, "health check")

    def verify_webhook_signature(
        self, headers: dict[str, str], raw_body: bytes
    ) -> bool:
        raise NotImplementedForPlatformError(self.platform_key, "webhook verification")

    def parse_webhook_event(
        self, payload: dict[str, Any]
    ) -> list[NormalizedWebhookEvent]:
        raise NotImplementedForPlatformError(self.platform_key, "webhook parsing")

    async def fetch_conversation_history(
        self, account: Any, since: datetime | None = None
    ) -> list[dict[str, Any]]:
        raise NotImplementedForPlatformError(self.platform_key, "history sync")

    async def send_message(
        self,
        account: Any,
        recipient_id: str,
        content: str | None,
        attachments: list[AttachmentPayload] | None = None,
    ) -> SendMessageResult:
        raise NotImplementedForPlatformError(self.platform_key, "messaging")

    def get_messaging_window(self, conversation: Any) -> MessagingWindowStatus:
        raise NotImplementedForPlatformError(self.platform_key, "messaging window")

    async def publish_post(self, account: Any, post: Any) -> str:
        raise NotImplementedForPlatformError(self.platform_key, "publishing")

    async def fetch_insights(self, account: Any, period: str) -> dict[str, Any]:
        raise NotImplementedForPlatformError(self.platform_key, "insights")

    async def disconnect(self, account: Any) -> bool:
        raise NotImplementedForPlatformError(self.platform_key, "disconnect")


class WhatsAppStubAdapter(ComingSoonStubAdapter):
    platform_key = "whatsapp"


class TikTokStubAdapter(ComingSoonStubAdapter):
    platform_key = "tiktok"


class LinkedInStubAdapter(ComingSoonStubAdapter):
    platform_key = "linkedin"
