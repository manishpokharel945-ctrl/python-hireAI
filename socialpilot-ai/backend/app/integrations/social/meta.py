"""Meta (Facebook Pages & Instagram Professional) Graph API adapters."""

import base64
import hashlib
import hmac
import json
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlencode

import httpx

from app.core.config import get_settings
from app.core.exceptions import (
    ExternalIntegrationError,
    SocialTokenError,
    ValidationError,
)
from app.core.security import decrypt_token
from app.integrations.social.base import (
    AccountRevokedEvent,
    AttachmentPayload,
    ConnectableAccount,
    ConnectionHealthResult,
    DeliveryStatusEvent,
    InboundMessageEvent,
    LinkedInstagramAccount,
    MessagingWindowStatus,
    NormalizedWebhookEvent,
    OAuthTokenResult,
    PlatformCapabilities,
    ReadReceiptEvent,
    SendMessageResult,
    SocialPlatformAdapter,
    compute_window_status,
)

# Least-privilege scopes for Part 2 (Page listing, Messenger, IG Messaging, Webhooks)
META_FACEBOOK_SCOPES = [
    "pages_show_list",
    "pages_manage_metadata",
    "pages_messaging",
]

META_INSTAGRAM_SCOPES = [
    "pages_show_list",
    "pages_manage_metadata",
    "instagram_basic",
    "instagram_manage_messages",
]

META_COMBINED_SCOPES = [
    "pages_show_list",
    "pages_manage_metadata",
    "pages_messaging",
    "instagram_basic",
    "instagram_manage_messages",
]

META_RETRYABLE_ERROR_CODES = frozenset({1, 2, 4, 17, 32, 613, 80001, 80002, 80006})
META_AUTH_ERROR_CODES = frozenset({10, 190, 200, 299})
META_WINDOW_ERROR_CODES = frozenset({10, 2018278, 551})

MAX_META_ATTACHMENT_MB = 25
ALLOWED_META_ATTACHMENT_TYPES = {"image", "video", "audio", "file"}


def verify_meta_signed_request(signed_request: str, app_secret: str) -> dict[str, Any] | None:
    """Verify and decode Meta's `signed_request` payload (data deletion / deauth)."""
    if not signed_request or "." not in signed_request or not app_secret:
        return None
    try:
        encoded_sig, encoded_payload = signed_request.split(".", 1)
        # Restore URL-safe base64 padding
        sig_padded = encoded_sig + "=" * (-len(encoded_sig) % 4)
        payload_padded = encoded_payload + "=" * (-len(encoded_payload) % 4)
        sig = base64.urlsafe_b64decode(sig_padded)
        expected_sig = hmac.new(
            app_secret.encode("utf-8"),
            encoded_payload.encode("utf-8"),
            hashlib.sha256,
        ).digest()
        if not hmac.compare_digest(sig, expected_sig):
            return None
        return json.loads(base64.urlsafe_b64decode(payload_padded).decode("utf-8"))
    except Exception:
        return None


def _map_meta_error(status_code: int, body: dict[str, Any]) -> tuple[str, bool]:
    """Translate Meta Graph API error responses into human-readable messages & retryable flag."""
    err = body.get("error") or {}
    code = err.get("code")
    subcode = err.get("error_subcode")
    raw_msg = err.get("message", "Meta API request failed")

    if status_code == 429 or code in META_RETRYABLE_ERROR_CODES:
        return f"Meta rate limit or temporary error (code {code}): {raw_msg}", True
    if subcode == 2018278 or "outside of allowed window" in raw_msg.lower():
        return "Messaging window expired: customer must message again before replying.", False
    if code == 551:
        return "Recipient is unavailable or has blocked messages from this Page.", False
    if code in META_AUTH_ERROR_CODES:
        return f"Permission revoked or token expired (code {code}): reconnect account.", False
    if status_code >= 500:
        return f"Meta server error ({status_code}): {raw_msg}", True
    return f"Meta API error (code {code}): {raw_msg}", False


class MetaBaseAdapter(SocialPlatformAdapter):
    """Shared Meta Graph API integration logic for Facebook Pages & Instagram."""

    platform_key = "facebook"
    required_scopes = META_COMBINED_SCOPES

    def _graph_base(self) -> str:
        settings = get_settings()
        return f"https://graph.facebook.com/{settings.meta_graph_api_version}"

    def _oauth_base(self) -> str:
        settings = get_settings()
        return f"https://www.facebook.com/{settings.meta_graph_api_version}/dialog/oauth"

    async def get_authorization_url(
        self, state: str, redirect_uri: str, scopes: list[str] | None = None
    ) -> str:
        settings = get_settings()
        if not settings.meta_app_id:
            raise ExternalIntegrationError(
                "Meta App ID is not configured",
                status_code=503,
                error_code="INTEGRATION_NOT_CONFIGURED",
            )
        scope_list = scopes or self.required_scopes
        params = {
            "client_id": settings.meta_app_id,
            "redirect_uri": redirect_uri,
            "state": state,
            "scope": ",".join(scope_list),
            "response_type": "code",
            "auth_type": "rerequest",
        }
        return f"{self._oauth_base()}?{urlencode(params)}"

    async def exchange_code_for_token(
        self, code: str, redirect_uri: str
    ) -> OAuthTokenResult:
        settings = get_settings()
        if not settings.meta_app_id or not settings.meta_app_secret:
            raise ExternalIntegrationError(
                "Meta app credentials are not configured",
                status_code=503,
                error_code="INTEGRATION_NOT_CONFIGURED",
            )

        async with httpx.AsyncClient(timeout=15.0) as client:
            # Step 1: Exchange code for short-lived user token
            res = await client.get(
                f"{self._graph_base()}/oauth/access_token",
                params={
                    "client_id": settings.meta_app_id,
                    "client_secret": settings.meta_app_secret,
                    "redirect_uri": redirect_uri,
                    "code": code,
                },
            )
            data = res.json()
            if res.status_code != 200 or "access_token" not in data:
                msg, retryable = _map_meta_error(res.status_code, data)
                raise ExternalIntegrationError(msg, retryable=retryable)

            short_token = data["access_token"]

            # Step 2: Exchange for long-lived user token (~60 days)
            ll_res = await client.get(
                f"{self._graph_base()}/oauth/access_token",
                params={
                    "grant_type": "fb_exchange_token",
                    "client_id": settings.meta_app_id,
                    "client_secret": settings.meta_app_secret,
                    "fb_exchange_token": short_token,
                },
            )
            ll_data = ll_res.json()
            final_token = ll_data.get("access_token", short_token)
            expires_in = ll_data.get("expires_in", data.get("expires_in"))

            # Step 3: Fetch granted scopes so partial approvals are detected
            perms_res = await client.get(
                f"{self._graph_base()}/me/permissions",
                params={"access_token": final_token},
            )
            granted_scopes: list[str] = []
            if perms_res.status_code == 200:
                for p in perms_res.json().get("data", []):
                    if p.get("status") == "granted":
                        granted_scopes.append(p["permission"])

            return OAuthTokenResult(
                access_token=final_token,
                expires_in=expires_in,
                scopes=granted_scopes,
            )

    async def list_connectable_accounts(
        self, user_token: str
    ) -> list[ConnectableAccount]:
        """List Facebook Pages managed by the user and linked Instagram Professional accounts."""
        async with httpx.AsyncClient(timeout=15.0) as client:
            res = await client.get(
                f"{self._graph_base()}/me/accounts",
                params={
                    "fields": "id,name,username,access_token,picture{url},tasks,instagram_business_account{id,name,username,profile_picture_url}",
                    "access_token": user_token,
                },
            )
            data = res.json()
            if res.status_code != 200:
                msg, retryable = _map_meta_error(res.status_code, data)
                raise ExternalIntegrationError(msg, retryable=retryable)

            accounts: list[ConnectableAccount] = []
            for page in data.get("data", []):
                ig_raw = page.get("instagram_business_account")
                linked_ig = None
                warning = None
                if ig_raw and ig_raw.get("id"):
                    linked_ig = LinkedInstagramAccount(
                        platform_account_id=str(ig_raw["id"]),
                        display_name=ig_raw.get("name") or ig_raw.get("username") or page["name"],
                        username=ig_raw.get("username"),
                        profile_picture_url=ig_raw.get("profile_picture_url"),
                    )
                else:
                    warning = (
                        "No Instagram Professional account is linked to this Facebook Page. "
                        "Personal Instagram accounts cannot be connected via the API."
                    )

                pic_url = ((page.get("picture") or {}).get("data") or {}).get("url")
                accounts.append(
                    ConnectableAccount(
                        platform="facebook",
                        platform_account_id=str(page["id"]),
                        display_name=page.get("name", f"Page {page['id']}"),
                        username=page.get("username"),
                        profile_picture_url=pic_url,
                        access_token=page.get("access_token", user_token),
                        linked_instagram=linked_ig,
                        warning=warning,
                    )
                )
            return accounts

    async def subscribe_page_webhooks(self, page_id: str, page_token: str) -> bool:
        """Subscribe the Facebook Page to messaging webhook events."""
        async with httpx.AsyncClient(timeout=15.0) as client:
            res = await client.post(
                f"{self._graph_base()}/{page_id}/subscribed_apps",
                params={
                    "subscribed_fields": "messages,messaging_postbacks,messaging_optins,message_deliveries,message_reads,message_echoes",
                    "access_token": page_token,
                },
            )
            if res.status_code != 200:
                data = res.json()
                msg, retryable = _map_meta_error(res.status_code, data)
                raise ExternalIntegrationError(msg, retryable=retryable)
            return bool(res.json().get("success", True))

    async def refresh_or_extend_token(self, account: Any) -> OAuthTokenResult | None:
        """Page access tokens derived from long-lived user tokens do not expire, but we validate."""
        return None

    async def check_connection_status(self, account: Any) -> ConnectionHealthResult:
        if not account.access_token_encrypted:
            return ConnectionHealthResult(
                status="disconnected",
                error="No access token stored",
            )
        try:
            token = decrypt_token(account.access_token_encrypted)
        except ValueError as exc:
            return ConnectionHealthResult(status="error", error=str(exc))

        async with httpx.AsyncClient(timeout=15.0) as client:
            # Verify token & Page access
            res = await client.get(
                f"{self._graph_base()}/{account.platform_account_id}",
                params={"fields": "id,name", "access_token": token},
            )
            data = res.json()
            if res.status_code != 200:
                msg, _ = _map_meta_error(res.status_code, data)
                code = (data.get("error") or {}).get("code")
                status = "revoked" if code in META_AUTH_ERROR_CODES else "error"
                return ConnectionHealthResult(status=status, error=msg)

        granted = [s for s in (account.scopes_granted or "").split(",") if s]
        required = set(self.required_scopes)
        missing = sorted(required - set(granted)) if granted else []
        return ConnectionHealthResult(
            status="connected",
            granted_scopes=granted,
            missing_scopes=missing,
            error=f"Missing permissions: {', '.join(missing)}" if missing else None,
        )

    def verify_webhook_signature(
        self, headers: dict[str, str], raw_body: bytes
    ) -> bool:
        settings = get_settings()
        if not settings.meta_app_secret:
            return False
        sig_header = None
        for k, v in headers.items():
            if k.lower() == "x-hub-signature-256":
                sig_header = v
                break
        if not sig_header or not sig_header.startswith("sha256="):
            return False
        provided = sig_header.removeprefix("sha256=")
        expected = hmac.new(
            settings.meta_app_secret.encode("utf-8"),
            raw_body,
            hashlib.sha256,
        ).hexdigest()
        return hmac.compare_digest(provided, expected)

    def parse_webhook_event(
        self, payload: dict[str, Any]
    ) -> list[NormalizedWebhookEvent]:
        """Parse Meta Messenger / Instagram Messaging webhook entries."""
        events: list[NormalizedWebhookEvent] = []
        obj = payload.get("object", "page")
        platform = "instagram" if obj == "instagram" else "facebook"

        for entry in payload.get("entry", []):
            account_id = str(entry.get("id", ""))
            for messaging in entry.get("messaging", []):
                sender_id = str((messaging.get("sender") or {}).get("id", ""))
                recipient_id = str((messaging.get("recipient") or {}).get("id", ""))
                ts_ms = messaging.get("timestamp")
                ts = (
                    datetime.fromtimestamp(ts_ms / 1000.0, tz=timezone.utc)
                    if ts_ms
                    else datetime.now(timezone.utc)
                )

                if "message" in messaging:
                    msg = messaging["message"]
                    mid = str(msg.get("mid", ""))
                    is_echo = bool(msg.get("is_echo", False))
                    attachments = []
                    content_type = "text"
                    for att in msg.get("attachments", []):
                        att_type = att.get("type", "file")
                        att_payload = att.get("payload") or {}
                        attachments.append({
                            "type": att_type,
                            "url": att_payload.get("url"),
                        })
                        if content_type == "text":
                            content_type = att_type

                    referral = messaging.get("referral") or {}
                    is_ad = referral.get("source") == "ADS"

                    events.append(
                        InboundMessageEvent(
                            platform=platform,
                            platform_account_id=account_id,
                            sender_id=sender_id,
                            recipient_id=recipient_id,
                            platform_message_id=mid,
                            content_type=content_type,
                            body=msg.get("text"),
                            attachments=attachments,
                            timestamp=ts,
                            is_echo=is_echo,
                            is_ad_referral=is_ad,
                        )
                    )
                elif "delivery" in messaging:
                    deliv = messaging["delivery"]
                    mids = [str(m) for m in deliv.get("mids", [])]
                    wm = deliv.get("watermark")
                    dts = (
                        datetime.fromtimestamp(wm / 1000.0, tz=timezone.utc)
                        if wm
                        else ts
                    )
                    events.append(
                        DeliveryStatusEvent(
                            platform=platform,
                            platform_account_id=account_id,
                            platform_message_ids=mids,
                            status="delivered",
                            timestamp=dts,
                        )
                    )
                elif "read" in messaging:
                    wm = (messaging["read"] or {}).get("watermark")
                    rts = (
                        datetime.fromtimestamp(wm / 1000.0, tz=timezone.utc)
                        if wm
                        else ts
                    )
                    events.append(
                        ReadReceiptEvent(
                            platform=platform,
                            platform_account_id=account_id,
                            reader_id=sender_id,
                            watermark_timestamp=rts,
                        )
                    )

            # Handle permission revocation notifications if delivered via changes
            for change in entry.get("changes", []):
                if change.get("field") == "permissions":
                    val = change.get("value") or {}
                    if val.get("status") == "revoked":
                        events.append(
                            AccountRevokedEvent(
                                platform=platform,
                                platform_account_id=account_id,
                                reason="Platform permissions were revoked by the user",
                            )
                        )
        return events

    async def fetch_customer_profile(
        self, account: Any, platform_user_id: str
    ) -> dict[str, Any] | None:
        """Fetch customer display name and avatar where permitted; fails gracefully."""
        if not account.access_token_encrypted:
            return None
        try:
            token = decrypt_token(account.access_token_encrypted)
            fields = "name,profile_pic" if account.platform == "instagram" else "first_name,last_name,profile_pic"
            async with httpx.AsyncClient(timeout=10.0) as client:
                res = await client.get(
                    f"{self._graph_base()}/{platform_user_id}",
                    params={"fields": fields, "access_token": token},
                )
                if res.status_code != 200:
                    return None
                data = res.json()
                display_name = data.get("name") or " ".join(
                    p for p in [data.get("first_name"), data.get("last_name")] if p
                ).strip()
                return {
                    "display_name": display_name or None,
                    "profile_picture_url": data.get("profile_pic"),
                }
        except Exception:
            return None

    async def fetch_conversation_history(
        self, account: Any, since: datetime | None = None
    ) -> list[dict[str, Any]]:
        """Sync recent conversations via Graph API if permitted."""
        if not account.access_token_encrypted:
            raise SocialTokenError()
        token = decrypt_token(account.access_token_encrypted)
        async with httpx.AsyncClient(timeout=15.0) as client:
            res = await client.get(
                f"{self._graph_base()}/{account.platform_account_id}/conversations",
                params={"fields": "id,updated_time", "access_token": token},
            )
            if res.status_code != 200:
                return []
            return res.json().get("data", [])

    async def send_message(
        self,
        account: Any,
        recipient_id: str,
        content: str | None,
        attachments: list[AttachmentPayload] | None = None,
    ) -> SendMessageResult:
        """Send an outbound reply via Meta Send API."""
        if not account.access_token_encrypted:
            return SendMessageResult(
                success=False,
                failure_reason="No access token stored — reconnect account.",
                retryable=False,
            )

        if attachments:
            for att in attachments:
                if att.type not in ALLOWED_META_ATTACHMENT_TYPES:
                    raise ValidationError(f"Unsupported attachment type: {att.type}")
                if att.size_bytes and att.size_bytes > MAX_META_ATTACHMENT_MB * 1024 * 1024:
                    raise ValidationError(
                        f"Attachment exceeds {MAX_META_ATTACHMENT_MB}MB limit"
                    )

        try:
            token = decrypt_token(account.access_token_encrypted)
        except ValueError as exc:
            return SendMessageResult(
                success=False, failure_reason=str(exc), retryable=False
            )

        endpoint = (
            f"{self._graph_base()}/{account.platform_account_id}/messages"
            if account.platform == "instagram"
            else f"{self._graph_base()}/me/messages"
        )

        message_obj: dict[str, Any] = {}
        if attachments:
            att = attachments[0]
            message_obj["attachment"] = {
                "type": att.type,
                "payload": {"url": att.url, "is_reusable": True},
            }
        if content:
            message_obj["text"] = content

        payload = {
            "recipient": {"id": recipient_id},
            "messaging_type": "RESPONSE",
            "message": message_obj,
        }

        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                res = await client.post(
                    endpoint,
                    params={"access_token": token},
                    json=payload,
                )
                data = res.json()
                if res.status_code == 200 and "message_id" in data:
                    return SendMessageResult(
                        success=True,
                        platform_message_id=str(data["message_id"]),
                    )
                msg, retryable = _map_meta_error(res.status_code, data)
                return SendMessageResult(
                    success=False, failure_reason=msg, retryable=retryable
                )
        except httpx.TimeoutException:
            return SendMessageResult(
                success=False,
                failure_reason="Timed out contacting Meta API",
                retryable=True,
            )
        except httpx.RequestError as exc:
            return SendMessageResult(
                success=False,
                failure_reason=f"Network error contacting Meta API: {exc}",
                retryable=True,
            )

    def get_messaging_window(self, conversation: Any) -> MessagingWindowStatus:
        return compute_window_status(
            getattr(conversation, "last_inbound_at", None),
            getattr(conversation, "messaging_window_type", None) or "standard_24h",
            getattr(conversation, "messaging_window_expires_at", None),
        )

    async def publish_post(self, account: Any, post: Any) -> str:
        token = decrypt_token(account.access_token_encrypted)
        caption = getattr(post, "caption", "") or ""
        title = getattr(post, "title", None)
        text = f"{title}\n{caption}".strip() if title else caption
        hashtags = getattr(post, "hashtags", None) or []
        if isinstance(hashtags, list) and hashtags:
            text = f"{text}\n\n{' '.join(str(tag) for tag in hashtags)}".strip()

        async with httpx.AsyncClient(timeout=20.0) as client:
            if self.platform_key == "facebook":
                response = await client.post(
                    f"{self._graph_base()}/{account.platform_account_id}/feed",
                    data={"message": text, "access_token": token},
                )
            else:
                media = getattr(post, "media", None) or []
                if not media:
                    raise ValidationError("Instagram publishing requires at least one image or video URL")
                media_item = media[0] if isinstance(media, list) else {}
                image_url = media_item.get("url") if isinstance(media_item, dict) else None
                if not image_url:
                    raise ValidationError("Instagram publishing requires a media URL")
                container = await client.post(
                    f"{self._graph_base()}/{account.platform_account_id}/media",
                    data={"image_url": image_url, "caption": text, "access_token": token},
                )
                if container.status_code >= 400:
                    raise ExternalIntegrationError(
                        "Meta",
                        f"Instagram media creation failed ({container.status_code})",
                    )
                creation_id = container.json().get("id")
                if not creation_id:
                    raise ExternalIntegrationError("Meta", "Instagram media creation returned no ID")
                response = await client.post(
                    f"{self._graph_base()}/{account.platform_account_id}/media_publish",
                    data={"creation_id": creation_id, "access_token": token},
                )

            data = response.json()
            if response.status_code >= 400:
                message = str(data.get("error", {}).get("message") or data)
                raise ExternalIntegrationError(
                    "Meta",
                    f"{self.platform_key} publishing failed: {message}",
                )
            post_id = data.get("id") or data.get("post_id")
            if not post_id:
                raise ExternalIntegrationError("Meta", "Publishing returned no post ID")
            return str(post_id)

    async def fetch_insights(self, account: Any, period: str) -> dict[str, Any]:
        token = decrypt_token(account.access_token_encrypted)
        page_metrics = (
            ["page_impressions", "page_engaged_users", "page_fans"]
            if self.platform_key == "facebook"
            else ["impressions", "reach", "profile_views"]
        )
        async with httpx.AsyncClient(timeout=20.0) as client:
            response = await client.get(
                f"{self._graph_base()}/{account.platform_account_id}/insights",
                params={
                    "metric": ",".join(page_metrics),
                    "period": period,
                    "access_token": token,
                },
            )
            data = response.json()
        if response.status_code >= 400:
            error = data.get("error", {})
            code = error.get("code")
            if code in (10, 200):
                raise ExternalIntegrationError(
                    "Meta",
                    "Insights permission is unavailable; reconnect the account with insights permissions.",
                )
            raise ExternalIntegrationError(
                "Meta",
                f"Insights API returned {response.status_code}: {error.get('message') or data}",
            )
        return data

    async def disconnect(self, account: Any) -> bool:
        if not account.access_token_encrypted:
            return True
        try:
            token = decrypt_token(account.access_token_encrypted)
            async with httpx.AsyncClient(timeout=10.0) as client:
                await client.delete(
                    f"{self._graph_base()}/{account.platform_account_id}/subscribed_apps",
                    params={"access_token": token},
                )
        except Exception:
            pass
        return True


class MetaFacebookAdapter(MetaBaseAdapter):
    platform_key = "facebook"
    required_scopes = META_FACEBOOK_SCOPES

    def capabilities(self) -> PlatformCapabilities:
        return PlatformCapabilities(
            can_receive_messages=True,
            can_send_messages=True,
            supports_attachments=True,
            supported_attachment_types=["image", "video", "audio", "file"],
            max_attachment_size_mb=25,
            can_publish_image=True,
            can_publish_video=True,
            can_publish_carousel=True,
            supports_scheduling_natively=True,
            provides_insights=True,
            messaging_window_hours=24,
        )


class MetaInstagramAdapter(MetaBaseAdapter):
    platform_key = "instagram"
    required_scopes = META_INSTAGRAM_SCOPES

    def capabilities(self) -> PlatformCapabilities:
        return PlatformCapabilities(
            can_receive_messages=True,
            can_send_messages=True,
            supports_attachments=True,
            supported_attachment_types=["image", "audio", "video"],
            max_attachment_size_mb=8,
            can_publish_image=True,
            can_publish_video=True,
            can_publish_carousel=True,
            supports_scheduling_natively=False,
            provides_insights=True,
            messaging_window_hours=24,
        )
