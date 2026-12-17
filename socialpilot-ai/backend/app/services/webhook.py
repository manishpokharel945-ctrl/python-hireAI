"""Webhook ingestion, idempotency, event processing, and Meta privacy callbacks."""

import hashlib
import json
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID

import structlog
from sqlalchemy import select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.dependencies import set_rls_context
from app.core.exceptions import WebhookSignatureError
from app.core.state_store import publish_sse_event
from app.integrations.social.base import (
    AccountRevokedEvent,
    DeliveryStatusEvent,
    InboundMessageEvent,
    ReadReceiptEvent,
)
from app.integrations.social.meta import MetaFacebookAdapter, verify_meta_signed_request
from app.models.domain import (
    Conversation,
    Customer,
    DataDeletionRequest,
    Message,
    SocialAccount,
    WebhookEvent,
)
from app.services.audit import AuditService
from app.services.events import emit_inbound_message_stored

logger = structlog.get_logger(__name__)

# Forward-only delivery status ordering so out-of-order events never regress status
STATUS_RANK = {
    "queued": 0,
    "failed": 0,
    "sent": 1,
    "delivered": 2,
    "read": 3,
}


def compute_deterministic_event_id(provider: str, entry: dict[str, Any]) -> str:
    """Compute a deterministic event ID from the webhook payload for DB deduplication."""
    raw = json.dumps(entry, sort_keys=True, separators=(",", ":"))
    digest = hashlib.sha256(f"{provider}:{raw}".encode("utf-8")).hexdigest()
    return f"{provider}_{digest}"


class WebhookService:
    """Handles webhook verification, idempotent persistence, and processing."""

    def __init__(self, db: AsyncSession):
        self.db = db
        self.audit = AuditService(db)

    async def ingest_meta_webhook(
        self, headers: dict[str, str], raw_body: bytes
    ) -> list[UUID]:
        """
        Verify signature, store raw webhook event(s) with unique constraint,
        and return IDs of newly persisted events to enqueue for async processing.
        """
        adapter = MetaFacebookAdapter()
        if not adapter.verify_webhook_signature(headers, raw_body):
            # Log invalid signature attempt WITHOUT storing payload as trusted
            await self.audit.log(
                "webhook.invalid_signature",
                actor_type="webhook",
                entity_type="webhook",
                metadata={"provider": "meta"},
            )
            await self.db.commit()
            raise WebhookSignatureError()

        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except Exception as exc:
            await logger.awarning("webhook_malformed_json", error=str(exc))
            return []

        obj = payload.get("object", "page")
        entries = payload.get("entry")
        if not isinstance(entries, list):
            return []

        new_event_ids: list[UUID] = []
        for entry in entries:
            single_payload = {"object": obj, "entry": [entry]}
            event_id = compute_deterministic_event_id("meta", single_payload)
            event = WebhookEvent(
                provider="meta",
                event_id=event_id,
                event_type=obj,
                payload=single_payload,
                signature_valid=True,
                status="received",
            )
            try:
                async with self.db.begin_nested():
                    self.db.add(event)
                    await self.db.flush()
                new_event_ids.append(event.id)
            except IntegrityError:
                # Duplicate webhook delivery detected at DB level — idempotent no-op
                await logger.ainfo("webhook_duplicate_ignored", event_id=event_id)

        await self.db.commit()
        return new_event_ids

    async def process_webhook_event(self, webhook_event_id: UUID) -> None:
        """Process a persisted WebhookEvent inside an isolated tenant transaction."""
        dialect = self.db.bind.dialect.name if self.db.bind else "postgresql"
        if dialect == "postgresql":
            await self.db.execute(text("SELECT set_config('app.bypass_rls', 'on', true)"))

        res = await self.db.execute(
            select(WebhookEvent).where(WebhookEvent.id == webhook_event_id)
        )
        we = res.scalar_one_or_none()
        if we is None or we.status in ("processed", "ignored"):
            return

        we.status = "processing"
        we.attempts = (we.attempts or 0) + 1
        await self.db.flush()

        payload = we.payload or {}
        adapter = MetaFacebookAdapter()
        events = adapter.parse_webhook_event(payload)

        if not events:
            we.status = "ignored"
            we.processed_at = datetime.now(timezone.utc)
            await self.db.commit()
            return

        sse_notifications: list[tuple[str, dict[str, Any]]] = []
        domain_events: list[tuple[UUID, UUID, UUID]] = []

        try:
            for norm_event in events:
                account = await self._resolve_social_account(
                    norm_event.platform, norm_event.platform_account_id
                )
                if account is None:
                    await logger.awarning(
                        "webhook_unknown_account",
                        platform=norm_event.platform,
                        platform_account_id=norm_event.platform_account_id,
                    )
                    continue

                # Switch into strict tenant RLS context
                if dialect == "postgresql":
                    await self.db.execute(text("SELECT set_config('app.bypass_rls', 'off', true)"))
                await set_rls_context(self.db, business_id=account.business_id)
                we.business_id = account.business_id

                if isinstance(norm_event, InboundMessageEvent):
                    await self._handle_message_event(
                        account, norm_event, sse_notifications, domain_events
                    )
                elif isinstance(norm_event, DeliveryStatusEvent):
                    await self._handle_delivery_event(
                        account, norm_event, sse_notifications
                    )
                elif isinstance(norm_event, ReadReceiptEvent):
                    await self._handle_read_receipt(
                        account, norm_event, sse_notifications
                    )
                elif isinstance(norm_event, AccountRevokedEvent):
                    await self._handle_account_revoked(
                        account, norm_event, sse_notifications
                    )

            we.status = "processed"
            we.error = None
            we.processed_at = datetime.now(timezone.utc)
            await self.db.commit()
        except Exception as exc:
            await self.db.rollback()
            if dialect == "postgresql":
                await self.db.execute(text("SELECT set_config('app.bypass_rls', 'on', true)"))
            res_err = await self.db.execute(
                select(WebhookEvent).where(WebhookEvent.id == webhook_event_id)
            )
            we_err = res_err.scalar_one_or_none()
            if we_err:
                we_err.status = "failed"
                we_err.error = str(exc)
                we_err.attempts = (we_err.attempts or 0) + 1
                await self.db.commit()
            raise

        # Publish realtime & internal domain events strictly AFTER DB commit
        for bid, sse_payload in sse_notifications:
            await publish_sse_event(bid, sse_payload)
        for bid_uuid, cid_uuid, mid_uuid in domain_events:
            await emit_inbound_message_stored(
                business_id=bid_uuid,
                conversation_id=cid_uuid,
                message_id=mid_uuid,
            )

    async def _resolve_social_account(
        self, platform: str, platform_account_id: str
    ) -> SocialAccount | None:
        res = await self.db.execute(
            select(SocialAccount).where(
                SocialAccount.platform == platform,
                SocialAccount.platform_account_id == platform_account_id,
                SocialAccount.status != "disconnected",
            )
        )
        return res.scalar_one_or_none()

    async def _handle_message_event(
        self,
        account: SocialAccount,
        ev: InboundMessageEvent,
        sse_notifications: list[tuple[str, dict[str, Any]]],
        domain_events: list[tuple[UUID, UUID, UUID]],
    ) -> None:
        """Handle both inbound customer messages and outbound echo events."""
        # For echoes, customer is the recipient; for inbound, customer is the sender
        customer_platform_id = ev.recipient_id if ev.is_echo else ev.sender_id

        # Check if this platform_message_id already exists (covers echo of our own send & webhook retries)
        if ev.platform_message_id:
            existing_msg = (
                await self.db.execute(
                    select(Message).where(
                        Message.business_id == account.business_id,
                        Message.social_account_id == account.id,
                        Message.platform_message_id == ev.platform_message_id,
                    )
                )
            ).scalar_one_or_none()
            if existing_msg:
                return

        # Find or create customer
        customer = (
            await self.db.execute(
                select(Customer).where(
                    Customer.business_id == account.business_id,
                    Customer.platform == account.platform,
                    Customer.platform_user_id == customer_platform_id,
                )
            )
        ).scalar_one_or_none()

        if customer is None:
            profile = None
            if not ev.is_echo and account.platform in ("facebook", "instagram"):
                meta_adapter = MetaFacebookAdapter()
                profile = await meta_adapter.fetch_customer_profile(
                    account, customer_platform_id
                )
            customer = Customer(
                business_id=account.business_id,
                platform=account.platform,
                platform_user_id=customer_platform_id,
                display_name=(profile or {}).get("display_name")
                or f"{account.platform.title()} User {customer_platform_id[-4:]}",
                profile_picture_url=(profile or {}).get("profile_picture_url"),
                first_seen_at=ev.timestamp,
                last_interaction_at=ev.timestamp,
            )
            self.db.add(customer)
            await self.db.flush()
        else:
            customer.last_interaction_at = ev.timestamp

        # Find or create conversation
        conversation = (
            await self.db.execute(
                select(Conversation).where(
                    Conversation.business_id == account.business_id,
                    Conversation.social_account_id == account.id,
                    Conversation.customer_id == customer.id,
                )
            )
        ).scalar_one_or_none()

        created_new_conv = False
        if conversation is None:
            created_new_conv = True
            conversation = Conversation(
                business_id=account.business_id,
                social_account_id=account.id,
                customer_id=customer.id,
                status="open" if ev.is_echo else "new",
                unread_count=0,
            )
            self.db.add(conversation)
            await self.db.flush()

        # Insert message (protected by unique partial index on social_account_id + platform_message_id)
        message = Message(
            business_id=account.business_id,
            conversation_id=conversation.id,
            social_account_id=account.id,
            direction="outbound" if ev.is_echo else "inbound",
            sender_type="staff" if ev.is_echo else "customer",
            platform_message_id=ev.platform_message_id or None,
            content_type=ev.content_type,
            body=ev.body,
            attachments=ev.attachments or None,
            delivery_status="sent" if ev.is_echo else "delivered",
            platform_timestamp=ev.timestamp,
        )
        try:
            async with self.db.begin_nested():
                self.db.add(message)
                await self.db.flush()
        except IntegrityError:
            return

        conversation.last_message_at = ev.timestamp
        if ev.is_echo:
            conversation.last_outbound_at = ev.timestamp
            if conversation.status in ("new", "open", "waiting_for_staff"):
                conversation.status = "waiting_for_customer"
        else:
            conversation.last_inbound_at = ev.timestamp
            conversation.unread_count = (conversation.unread_count or 0) + 1
            window_type = "ad_7d" if ev.is_ad_referral else "standard_24h"
            hours = 168 if ev.is_ad_referral else 24
            conversation.messaging_window_type = window_type
            conversation.messaging_window_expires_at = ev.timestamp + timedelta(hours=hours)
            if not created_new_conv:
                if conversation.status == "resolved":
                    conversation.status = "open"
                elif conversation.status in ("open", "waiting_for_customer"):
                    conversation.status = "waiting_for_staff"

        bid_str = str(account.business_id)
        sse_notifications.append((
            bid_str,
            {
                "id": str(message.id),
                "type": "message.created",
                "business_id": bid_str,
                "conversation_id": str(conversation.id),
                "assigned_to": str(conversation.assigned_to) if conversation.assigned_to else None,
                "message": {
                    "id": str(message.id),
                    "conversation_id": str(conversation.id),
                    "direction": message.direction,
                    "sender_type": message.sender_type,
                    "body": message.body,
                    "delivery_status": message.delivery_status,
                    "created_at": message.created_at.isoformat(),
                },
            },
        ))
        sse_notifications.append((
            bid_str,
            {
                "id": f"conv_{conversation.id}_{message.id}",
                "type": "conversation.updated",
                "business_id": bid_str,
                "conversation_id": str(conversation.id),
                "assigned_to": str(conversation.assigned_to) if conversation.assigned_to else None,
            },
        ))
        if not ev.is_echo:
            domain_events.append((account.business_id, conversation.id, message.id))

    async def _handle_delivery_event(
        self,
        account: SocialAccount,
        ev: DeliveryStatusEvent,
        sse_notifications: list[tuple[str, dict[str, Any]]],
    ) -> None:
        if not ev.platform_message_ids:
            return
        res = await self.db.execute(
            select(Message).where(
                Message.business_id == account.business_id,
                Message.social_account_id == account.id,
                Message.platform_message_id.in_(ev.platform_message_ids),
            )
        )
        for msg in res.scalars().all():
            if STATUS_RANK.get(msg.delivery_status, 0) < STATUS_RANK["delivered"]:
                msg.delivery_status = "delivered"
                sse_notifications.append((
                    str(account.business_id),
                    {
                        "id": f"status_{msg.id}_delivered",
                        "type": "message.status_updated",
                        "business_id": str(account.business_id),
                        "conversation_id": str(msg.conversation_id),
                        "message_id": str(msg.id),
                        "delivery_status": "delivered",
                    },
                ))

    async def _handle_read_receipt(
        self,
        account: SocialAccount,
        ev: ReadReceiptEvent,
        sse_notifications: list[tuple[str, dict[str, Any]]],
    ) -> None:
        customer = (
            await self.db.execute(
                select(Customer).where(
                    Customer.business_id == account.business_id,
                    Customer.platform == account.platform,
                    Customer.platform_user_id == ev.reader_id,
                )
            )
        ).scalar_one_or_none()
        if not customer:
            return

        conv = (
            await self.db.execute(
                select(Conversation).where(
                    Conversation.business_id == account.business_id,
                    Conversation.social_account_id == account.id,
                    Conversation.customer_id == customer.id,
                )
            )
        ).scalar_one_or_none()
        if not conv:
            return

        # Out-of-order safety: only mark messages already sent/delivered at or before watermark
        res = await self.db.execute(
            select(Message).where(
                Message.business_id == account.business_id,
                Message.conversation_id == conv.id,
                Message.direction == "outbound",
                Message.delivery_status.in_(["sent", "delivered"]),
                Message.created_at <= ev.watermark_timestamp,
            )
        )
        for msg in res.scalars().all():
            msg.delivery_status = "read"
            sse_notifications.append((
                str(account.business_id),
                {
                    "id": f"status_{msg.id}_read",
                    "type": "message.status_updated",
                    "business_id": str(account.business_id),
                    "conversation_id": str(conv.id),
                    "assigned_to": str(conv.assigned_to) if conv.assigned_to else None,
                    "message_id": str(msg.id),
                    "delivery_status": "read",
                },
            ))

    async def _handle_account_revoked(
        self,
        account: SocialAccount,
        ev: AccountRevokedEvent,
        sse_notifications: list[tuple[str, dict[str, Any]]],
    ) -> None:
        account.status = "revoked"
        account.last_error = ev.reason
        sse_notifications.append((
            str(account.business_id),
            {
                "id": f"acct_{account.id}_revoked",
                "type": "account.status_changed",
                "business_id": str(account.business_id),
                "social_account_id": str(account.id),
                "status": "revoked",
                "last_error": ev.reason,
            },
        ))

    # --- Meta Data Deletion & Deauthorization Callbacks ---

    async def handle_data_deletion(self, signed_request: str) -> dict[str, str]:
        """Process Meta's GDPR User Data Deletion Callback."""
        settings = get_settings()
        data = verify_meta_signed_request(signed_request, settings.meta_app_secret)
        if not data or not data.get("user_id"):
            raise WebhookSignatureError()

        platform_user_id = str(data["user_id"])
        code = f"del_{secrets.token_hex(8)}"

        dialect = self.db.bind.dialect.name if self.db.bind else "postgresql"
        if dialect == "postgresql":
            await self.db.execute(text("SELECT set_config('app.bypass_rls', 'on', true)"))

        # Anonymize customer records matching platform_user_id
        await self.db.execute(
            update(Customer)
            .where(Customer.platform_user_id == platform_user_id)
            .values(
                display_name="Deleted User",
                profile_picture_url=None,
                phone=None,
                email=None,
                notes=None,
            )
        )

        record = DataDeletionRequest(
            provider="meta",
            platform_user_id=platform_user_id,
            confirmation_code=code,
            status="completed",
            completed_at=datetime.now(timezone.utc),
        )
        self.db.add(record)
        await self.audit.log(
            "webhook.meta_data_deletion",
            actor_type="webhook",
            entity_type="data_deletion_request",
            entity_id=code,
            metadata={"platform_user_id": platform_user_id},
        )
        await self.db.commit()

        status_url = f"{settings.backend_url}/api/v1/webhooks/meta/data-deletion/status?code={code}"
        return {"url": status_url, "confirmation_code": code}

    async def get_data_deletion_status(self, code: str) -> dict[str, Any] | None:
        res = await self.db.execute(
            select(DataDeletionRequest).where(
                DataDeletionRequest.confirmation_code == code
            )
        )
        rec = res.scalar_one_or_none()
        if not rec:
            return None
        return {
            "confirmation_code": rec.confirmation_code,
            "provider": rec.provider,
            "status": rec.status,
            "requested_at": rec.requested_at.isoformat(),
            "completed_at": rec.completed_at.isoformat() if rec.completed_at else None,
        }

    async def handle_deauthorization(self, signed_request: str) -> None:
        """Process Meta Deauthorize Callback URL."""
        settings = get_settings()
        data = verify_meta_signed_request(signed_request, settings.meta_app_secret)
        if not data:
            raise WebhookSignatureError()

        await self.audit.log(
            "webhook.meta_deauthorize",
            actor_type="webhook",
            metadata={"user_id": data.get("user_id")},
        )
        await self.db.commit()
