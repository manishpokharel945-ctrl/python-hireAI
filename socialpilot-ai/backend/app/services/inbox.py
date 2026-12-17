"""Unified Inbox service — conversations, state machine, messaging, assignments."""

import base64
import json
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

import structlog
from sqlalchemy import and_, exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import TenantContext, set_rls_context
from app.core.exceptions import (
    ExternalIntegrationError,
    InvalidStateTransitionError,
    MessagingWindowClosedError,
    NotFoundError,
    ValidationError,
)
from app.core.state_store import check_outbound_account_rate_limit, publish_sse_event
from app.integrations.social.base import AttachmentPayload
from app.integrations.social.registry import get_adapter
from app.models.business import BusinessMember
from app.models.domain import AISetting, Conversation, Customer, Message, SocialAccount
from app.models.user import User
from app.repositories import (
    ConversationRepository,
    CustomerRepository,
    MessageRepository,
    SocialAccountRepository,
)
from app.services.audit import AuditService

logger = structlog.get_logger(__name__)

# Explicit conversation status state machine
ALLOWED_STATUS_TRANSITIONS: dict[str, set[str]] = {
    "new": {"open", "waiting_for_customer", "waiting_for_staff", "resolved", "ai_handling"},
    "open": {"waiting_for_customer", "waiting_for_staff", "resolved", "ai_handling"},
    "waiting_for_staff": {"open", "waiting_for_customer", "resolved", "ai_handling"},
    "waiting_for_customer": {"open", "waiting_for_staff", "resolved", "ai_handling"},
    "ai_handling": {"open", "waiting_for_customer", "waiting_for_staff", "resolved"},
    "resolved": {"open"},
}

STATUS_RANK = {"queued": 0, "failed": 0, "sent": 1, "delivered": 2, "read": 3}


def encode_cursor(ts: datetime, item_id: UUID) -> str:
    payload = json.dumps({"ts": ts.isoformat(), "id": str(item_id)})
    return base64.urlsafe_b64encode(payload.encode()).decode()


def decode_cursor(cursor: str) -> tuple[datetime, UUID]:
    try:
        raw = base64.urlsafe_b64decode(cursor.encode()).decode()
        data = json.loads(raw)
        return datetime.fromisoformat(data["ts"]), UUID(data["id"])
    except Exception as exc:
        raise ValidationError("Invalid pagination cursor") from exc


def _enqueue_outbound_task(business_id: UUID, message_id: UUID) -> None:
    """Dispatch Celery outbound message task without failing if broker is offline in tests."""
    try:
        from app.workers.tasks import dispatch_outbound_message
        dispatch_outbound_message.delay(str(business_id), str(message_id))
    except Exception as exc:
        # In unit/API tests without a running broker, the test can invoke dispatch directly
        logger.warning("celery_dispatch_skipped", error=str(exc), message_id=str(message_id))


class InboxService:
    """Manages Unified Inbox queries, assignments, state changes, and replies."""

    def __init__(self, db: AsyncSession, ctx: TenantContext):
        self.db = db
        self.ctx = ctx
        self.conv_repo = ConversationRepository(db, ctx)
        self.msg_repo = MessageRepository(db, ctx)
        self.customer_repo = CustomerRepository(db, ctx)
        self.account_repo = SocialAccountRepository(db, ctx)
        self.audit = AuditService(db)

    async def _serialize_conversation(self, conv: Conversation) -> dict[str, Any]:
        customer = (
            await self.customer_repo.get_by_id(conv.customer_id)
            if conv.customer_id
            else None
        )
        account = (
            await self.account_repo.get_by_id(conv.social_account_id)
            if conv.social_account_id
            else None
        )
        assignee = None
        if conv.assigned_to:
            assignee = (
                await self.db.execute(select(User).where(User.id == conv.assigned_to))
            ).scalar_one_or_none()

        last_msg = (
            await self.db.execute(
                select(Message)
                .where(
                    Message.business_id == self.ctx.business_id,
                    Message.conversation_id == conv.id,
                )
                .order_by(Message.created_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()

        platform = account.platform if account else (customer.platform if customer else None)
        if account:
            adapter = get_adapter(account.platform)
            window = adapter.get_messaging_window(conv).model_dump()
            caps = account.capabilities or adapter.capabilities().model_dump()
            is_mock = bool((account.metadata_ or {}).get("is_mock", False))
        else:
            window = {"is_open": False, "expires_at": None, "window_type": "closed", "reason": "Account missing"}
            caps = {}
            is_mock = False

        return {
            "id": conv.id,
            "business_id": conv.business_id,
            "social_account_id": conv.social_account_id,
            "platform": platform,
            "account_display_name": account.display_name if account else None,
            "is_mock": is_mock,
            "customer": customer,
            "status": conv.status,
            "assigned_to": conv.assigned_to,
            "assignee_name": assignee.full_name if assignee else None,
            "last_message_at": conv.last_message_at,
            "last_inbound_at": conv.last_inbound_at,
            "last_outbound_at": conv.last_outbound_at,
            "last_message_preview": (last_msg.body or f"[{last_msg.content_type}]")[:120] if last_msg else None,
            "unread_count": conv.unread_count,
            "ai_enabled": conv.ai_enabled,
            "ai_unavailable_flag": bool(conv.ai_unavailable_flag),
            "ai_status_note": conv.ai_status_note,
            "consecutive_ai_replies": int(conv.consecutive_ai_replies or 0),
            "summary": conv.summary,
            "messaging_window": window,
            "capabilities": caps,
            "created_at": conv.created_at,
            "updated_at": conv.updated_at,
        }

    async def list_conversations(
        self,
        *,
        cursor: str | None = None,
        limit: int = 20,
        status: str | None = None,
        platform: str | None = None,
        social_account_id: UUID | None = None,
        assigned_to: str | None = None,
        unread_only: bool = False,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        q: str | None = None,
    ) -> dict[str, Any]:
        stmt = self.conv_repo.inbox_scoped_select()

        if status:
            stmt = stmt.where(Conversation.status == status)
        if social_account_id:
            stmt = stmt.where(Conversation.social_account_id == social_account_id)
        if platform:
            stmt = stmt.join(
                SocialAccount, SocialAccount.id == Conversation.social_account_id
            ).where(SocialAccount.platform == platform)
        if assigned_to == "me":
            stmt = stmt.where(Conversation.assigned_to == self.ctx.user_id)
        elif assigned_to == "unassigned":
            stmt = stmt.where(Conversation.assigned_to.is_(None))
        elif assigned_to:
            try:
                stmt = stmt.where(Conversation.assigned_to == UUID(assigned_to))
            except ValueError as exc:
                raise ValidationError("Invalid assigned_to UUID") from exc

        if unread_only:
            stmt = stmt.where(Conversation.unread_count > 0)
        if date_from:
            stmt = stmt.where(Conversation.last_message_at >= date_from)
        if date_to:
            stmt = stmt.where(Conversation.last_message_at <= date_to)

        if q and q.strip():
            term = f"%{q.strip()}%"
            customer_match = exists().where(
                and_(
                    Customer.id == Conversation.customer_id,
                    Customer.business_id == self.ctx.business_id,
                    Customer.display_name.ilike(term),
                )
            )
            message_match = exists().where(
                and_(
                    Message.conversation_id == Conversation.id,
                    Message.business_id == self.ctx.business_id,
                    Message.body.ilike(term),
                )
            )
            stmt = stmt.where(or_(customer_match, message_match))

        sort_col = func.coalesce(Conversation.last_message_at, Conversation.created_at)
        if cursor:
            c_ts, c_id = decode_cursor(cursor)
            stmt = stmt.where(
                or_(sort_col < c_ts, and_(sort_col == c_ts, Conversation.id < c_id))
            )

        stmt = stmt.order_by(sort_col.desc(), Conversation.id.desc()).limit(limit + 1)
        rows = list((await self.db.execute(stmt)).scalars().all())
        has_more = len(rows) > limit
        page_rows = rows[:limit]

        items = [await self._serialize_conversation(c) for c in page_rows]
        next_cursor = None
        if has_more and page_rows:
            last = page_rows[-1]
            next_cursor = encode_cursor(last.last_message_at or last.created_at, last.id)

        return {"items": items, "next_cursor": next_cursor, "has_more": has_more}

    async def get_conversation(self, conversation_id: UUID) -> dict[str, Any]:
        conv = await self.conv_repo.get_visible_by_id(conversation_id)
        if conv is None:
            raise NotFoundError("Conversation", str(conversation_id))
        return await self._serialize_conversation(conv)

    async def list_messages(
        self,
        conversation_id: UUID,
        *,
        cursor: str | None = None,
        limit: int = 30,
    ) -> dict[str, Any]:
        conv = await self.conv_repo.get_visible_by_id(conversation_id)
        if conv is None:
            raise NotFoundError("Conversation", str(conversation_id))

        stmt = self.msg_repo.scoped_select().where(
            Message.conversation_id == conversation_id
        )
        if cursor:
            c_ts, c_id = decode_cursor(cursor)
            stmt = stmt.where(
                or_(
                    Message.created_at < c_ts,
                    and_(Message.created_at == c_ts, Message.id < c_id),
                )
            )

        stmt = stmt.order_by(Message.created_at.desc(), Message.id.desc()).limit(limit + 1)
        rows = list((await self.db.execute(stmt)).scalars().all())
        has_more = len(rows) > limit
        page_rows = rows[:limit]

        user_ids = {m.sender_user_id for m in page_rows if m.sender_user_id}
        user_names: dict[UUID, str] = {}
        if user_ids:
            u_res = await self.db.execute(select(User).where(User.id.in_(user_ids)))
            user_names = {u.id: u.full_name for u in u_res.scalars().all()}

        items = [
            {
                "id": m.id,
                "business_id": m.business_id,
                "conversation_id": m.conversation_id,
                "social_account_id": m.social_account_id,
                "direction": m.direction,
                "sender_type": m.sender_type,
                "sender_user_id": m.sender_user_id,
                "sender_name": user_names.get(m.sender_user_id) if m.sender_user_id else None,
                "platform_message_id": m.platform_message_id,
                "client_idempotency_key": m.client_idempotency_key,
                "content_type": m.content_type,
                "body": m.body,
                "attachments": m.attachments,
                "delivery_status": m.delivery_status,
                "failure_reason": m.failure_reason,
                "detected_language": m.detected_language,
                "metadata": m.attachments,
                "platform_timestamp": m.platform_timestamp,
                "created_at": m.created_at,
            }
            for m in page_rows
        ]
        next_cursor = None
        if has_more and page_rows:
            last = page_rows[-1]
            next_cursor = encode_cursor(last.created_at, last.id)

        return {"items": items, "next_cursor": next_cursor, "has_more": has_more}

    async def send_staff_reply(
        self,
        conversation_id: UUID,
        *,
        body: str | None,
        attachments: list[AttachmentPayload],
        client_idempotency_key: str,
        dispatch_task: bool = True,
    ) -> dict[str, Any]:
        if (not body or not body.strip()) and not attachments:
            raise ValidationError("Message body or attachment is required")

        conv = await self.conv_repo.get_visible_by_id(conversation_id)
        if conv is None:
            raise NotFoundError("Conversation", str(conversation_id))

        # Idempotent check before anything else
        existing = await self.msg_repo.get_by_client_idempotency_key(
            conversation_id, client_idempotency_key
        )
        if existing is not None:
            return {
                "id": existing.id,
                "business_id": existing.business_id,
                "conversation_id": existing.conversation_id,
                "social_account_id": existing.social_account_id,
                "direction": existing.direction,
                "sender_type": existing.sender_type,
                "sender_user_id": existing.sender_user_id,
                "platform_message_id": existing.platform_message_id,
                "client_idempotency_key": existing.client_idempotency_key,
                "content_type": existing.content_type,
                "body": existing.body,
                "attachments": existing.attachments,
                "delivery_status": existing.delivery_status,
                "failure_reason": existing.failure_reason,
                "platform_timestamp": existing.platform_timestamp,
                "created_at": existing.created_at,
            }

        account = (
            await self.account_repo.get_by_id(conv.social_account_id)
            if conv.social_account_id
            else None
        )
        if account is None or account.status != "connected":
            raise ExternalIntegrationError(
                "Cannot send reply: connected social account is disconnected or needs reconnection.",
                status_code=422,
                error_code="ACCOUNT_NOT_CONNECTED",
            )

        adapter = get_adapter(account.platform)
        caps = adapter.capabilities()
        if not caps.can_send_messages:
            raise ValidationError(f"{account.platform} does not support sending replies")
        if attachments and not caps.supports_attachments:
            raise ValidationError(f"{account.platform} does not support attachments")

        window = adapter.get_messaging_window(conv)
        if not window.is_open:
            raise MessagingWindowClosedError(
                window.expires_at.isoformat() if window.expires_at else None
            )

        now = datetime.now(timezone.utc)
        content_type = attachments[0].type if attachments else "text"
        message = await self.msg_repo.create(
            conversation_id=conv.id,
            social_account_id=account.id,
            direction="outbound",
            sender_type="staff",
            sender_user_id=self.ctx.user_id,
            client_idempotency_key=client_idempotency_key,
            content_type=content_type,
            body=body.strip() if body else None,
            attachments=[a.model_dump() for a in attachments] if attachments else None,
            delivery_status="queued",
            platform_timestamp=now,
        )

        conv.last_outbound_at = now
        conv.last_message_at = now
        conv.consecutive_ai_replies = 0
        conv.ai_unavailable_flag = False
        conv.ai_status_note = None
        if conv.status in ("new", "open", "waiting_for_staff", "ai_handling"):
            conv.status = "waiting_for_customer"

        await self.db.commit()
        await self.db.refresh(message)

        await publish_sse_event(
            str(self.ctx.business_id),
            {
                "id": str(message.id),
                "type": "message.created",
                "business_id": str(self.ctx.business_id),
                "conversation_id": str(conv.id),
                "assigned_to": str(conv.assigned_to) if conv.assigned_to else None,
                "message": {
                    "id": str(message.id),
                    "conversation_id": str(conv.id),
                    "direction": message.direction,
                    "sender_type": message.sender_type,
                    "body": message.body,
                    "delivery_status": message.delivery_status,
                    "created_at": message.created_at.isoformat(),
                },
            },
        )

        if dispatch_task:
            _enqueue_outbound_task(self.ctx.business_id, message.id)

        return {
            "id": message.id,
            "business_id": message.business_id,
            "conversation_id": message.conversation_id,
            "social_account_id": message.social_account_id,
            "direction": message.direction,
            "sender_type": message.sender_type,
            "sender_user_id": message.sender_user_id,
            "platform_message_id": message.platform_message_id,
            "client_idempotency_key": message.client_idempotency_key,
            "content_type": message.content_type,
            "body": message.body,
            "attachments": message.attachments,
            "delivery_status": message.delivery_status,
            "failure_reason": message.failure_reason,
            "platform_timestamp": message.platform_timestamp,
            "created_at": message.created_at,
        }

    async def assign_conversation(
        self, conversation_id: UUID, assignee_id: UUID | None
    ) -> dict[str, Any]:
        conv = await self.conv_repo.get_visible_by_id(conversation_id)
        if conv is None:
            raise NotFoundError("Conversation", str(conversation_id))

        actor = (
            await self.db.execute(select(User).where(User.id == self.ctx.user_id))
        ).scalar_one()

        assignee_name = "Unassigned"
        if assignee_id is not None:
            member = (
                await self.db.execute(
                    select(BusinessMember).where(
                        BusinessMember.business_id == self.ctx.business_id,
                        BusinessMember.user_id == assignee_id,
                        BusinessMember.status == "active",
                    )
                )
            ).scalar_one_or_none()
            if member is None:
                raise ValidationError("Assignee is not an active member of this business")
            assignee_user = (
                await self.db.execute(select(User).where(User.id == assignee_id))
            ).scalar_one()
            assignee_name = assignee_user.full_name

        conv.assigned_to = assignee_id
        sys_text = (
            f"Assigned to {assignee_name} by {actor.full_name}"
            if assignee_id
            else f"Unassigned by {actor.full_name}"
        )
        await self.msg_repo.create(
            conversation_id=conv.id,
            social_account_id=conv.social_account_id,
            direction="outbound",
            sender_type="system",
            sender_user_id=self.ctx.user_id,
            content_type="text",
            body=sys_text,
            delivery_status="delivered",
            platform_timestamp=datetime.now(timezone.utc),
        )
        await self.audit.log(
            "conversation.assigned",
            actor_user_id=self.ctx.user_id,
            business_id=self.ctx.business_id,
            entity_type="conversation",
            entity_id=str(conv.id),
            metadata={"assignee_id": str(assignee_id) if assignee_id else None},
        )
        await self.db.commit()

        await publish_sse_event(
            str(self.ctx.business_id),
            {
                "id": f"assign_{conv.id}_{datetime.now(timezone.utc).timestamp()}",
                "type": "conversation.assigned",
                "business_id": str(self.ctx.business_id),
                "conversation_id": str(conv.id),
                "assigned_to": str(assignee_id) if assignee_id else None,
            },
        )
        return await self.get_conversation(conversation_id)

    async def update_status(
        self, conversation_id: UUID, target_status: str
    ) -> dict[str, Any]:
        conv = await self.conv_repo.get_visible_by_id(conversation_id)
        if conv is None:
            raise NotFoundError("Conversation", str(conversation_id))

        if conv.status != target_status:
            allowed = ALLOWED_STATUS_TRANSITIONS.get(conv.status, set())
            if target_status not in allowed:
                raise InvalidStateTransitionError(conv.status, target_status)

            actor = (
                await self.db.execute(select(User).where(User.id == self.ctx.user_id))
            ).scalar_one()
            old_status = conv.status
            conv.status = target_status

            await self.msg_repo.create(
                conversation_id=conv.id,
                social_account_id=conv.social_account_id,
                direction="outbound",
                sender_type="system",
                sender_user_id=self.ctx.user_id,
                content_type="text",
                body=f"Marked {target_status.replace('_', ' ')} by {actor.full_name}",
                delivery_status="delivered",
                platform_timestamp=datetime.now(timezone.utc),
            )
            await self.audit.log(
                "conversation.status_changed",
                actor_user_id=self.ctx.user_id,
                business_id=self.ctx.business_id,
                entity_type="conversation",
                entity_id=str(conv.id),
                metadata={"from": old_status, "to": target_status},
            )
            await self.db.commit()

            await publish_sse_event(
                str(self.ctx.business_id),
                {
                    "id": f"status_{conv.id}_{target_status}",
                    "type": "conversation.updated",
                    "business_id": str(self.ctx.business_id),
                    "conversation_id": str(conv.id),
                    "assigned_to": str(conv.assigned_to) if conv.assigned_to else None,
                    "status": target_status,
                },
            )
        return await self.get_conversation(conversation_id)

    async def mark_read(self, conversation_id: UUID) -> dict[str, Any]:
        conv = await self.conv_repo.get_visible_by_id(conversation_id)
        if conv is None:
            raise NotFoundError("Conversation", str(conversation_id))
        conv.unread_count = 0
        await self.db.commit()
        await publish_sse_event(
            str(self.ctx.business_id),
            {
                "id": f"read_{conv.id}",
                "type": "conversation.updated",
                "business_id": str(self.ctx.business_id),
                "conversation_id": str(conv.id),
                "assigned_to": str(conv.assigned_to) if conv.assigned_to else None,
                "unread_count": 0,
            },
        )
        return await self.get_conversation(conversation_id)

    async def update_customer_notes(
        self, conversation_id: UUID, notes: str
    ) -> dict[str, Any]:
        conv = await self.conv_repo.get_visible_by_id(conversation_id)
        if conv is None:
            raise NotFoundError("Conversation", str(conversation_id))
        if not conv.customer_id:
            raise NotFoundError("Customer")
        customer = await self.customer_repo.get_by_id(conv.customer_id)
        if not customer:
            raise NotFoundError("Customer")
        customer.notes = notes
        await self.audit.log(
            "customer.notes_updated",
            actor_user_id=self.ctx.user_id,
            business_id=self.ctx.business_id,
            entity_type="customer",
            entity_id=str(customer.id),
        )
        await self.db.commit()
        return await self.get_conversation(conversation_id)

    async def unread_count(self) -> int:
        stmt = self.conv_repo.inbox_scoped_select().with_only_columns(
            func.coalesce(func.sum(Conversation.unread_count), 0)
        )
        return int((await self.db.execute(stmt)).scalar_one())


async def dispatch_outbound_message_async(
    db: AsyncSession,
    business_id: UUID,
    message_id: UUID,
    *,
    is_final_attempt: bool = False,
) -> tuple[bool, bool]:
    """
    Execute outbound platform delivery for a queued message.
    Returns (succeeded, should_retry).
    """
    await set_rls_context(db, business_id=business_id)

    msg = (
        await db.execute(
            select(Message).where(
                Message.id == message_id, Message.business_id == business_id
            )
        )
    ).scalar_one_or_none()
    if msg is None or msg.delivery_status in ("sent", "delivered", "read"):
        return True, False

    conv = (
        await db.execute(
            select(Conversation).where(
                Conversation.id == msg.conversation_id,
                Conversation.business_id == business_id,
            )
        )
    ).scalar_one_or_none()
    if conv is None or not conv.social_account_id or not conv.customer_id:
        msg.delivery_status = "failed"
        msg.failure_reason = "Conversation or linked social account missing"
        await db.commit()
        return False, False

    account = (
        await db.execute(
            select(SocialAccount).where(
                SocialAccount.id == conv.social_account_id,
                SocialAccount.business_id == business_id,
            )
        )
    ).scalar_one_or_none()
    customer = (
        await db.execute(
            select(Customer).where(
                Customer.id == conv.customer_id,
                Customer.business_id == business_id,
            )
        )
    ).scalar_one_or_none()

    if not account or account.status != "connected" or not customer or not customer.platform_user_id:
        msg.delivery_status = "failed"
        msg.failure_reason = "Social account disconnected or recipient unavailable"
        await db.commit()
        return False, False

    allowed, retry_after = await check_outbound_account_rate_limit(str(account.id))
    if not allowed:
        if is_final_attempt:
            msg.delivery_status = "failed"
            msg.failure_reason = f"Rate limited (retry after {retry_after}s)"
            await db.commit()
        return False, True

    # Race-condition guard: if AI auto-replies were paused or conversation AI
    # was disabled after this message was queued (and not explicitly staff-approved),
    # abort outbound delivery cleanly.
    if msg.sender_type == "ai" and not (msg.metadata_json or {}).get("human_approved"):
        ai_setting = (
            await db.execute(
                select(AISetting).where(AISetting.business_id == business_id)
            )
        ).scalar_one_or_none()
        if (
            ai_setting is None
            or ai_setting.paused_at is not None
            or not ai_setting.auto_reply_enabled
            or not conv.ai_enabled
        ):
            msg.delivery_status = "failed"
            msg.failure_reason = "Cancelled: AI auto-replies paused before dispatch"
            await db.commit()
            await publish_sse_event(
                str(business_id),
                {
                    "id": f"status_{msg.id}_cancelled",
                    "type": "message.status_updated",
                    "business_id": str(business_id),
                    "conversation_id": str(conv.id),
                    "assigned_to": str(conv.assigned_to) if conv.assigned_to else None,
                    "message_id": str(msg.id),
                    "delivery_status": msg.delivery_status,
                },
            )
            return False, False

    adapter = get_adapter(account.platform)
    atts = [AttachmentPayload(**a) for a in (msg.attachments or [])] if msg.attachments else None
    result = await adapter.send_message(account, customer.platform_user_id, msg.body, atts)

    if result.success:
        msg.platform_message_id = result.platform_message_id
        if STATUS_RANK.get(msg.delivery_status, 0) < STATUS_RANK["sent"]:
            msg.delivery_status = "sent"
        msg.failure_reason = None
        await db.commit()
        await publish_sse_event(
            str(business_id),
            {
                "id": f"status_{msg.id}_{msg.delivery_status}",
                "type": "message.status_updated",
                "business_id": str(business_id),
                "conversation_id": str(conv.id),
                "assigned_to": str(conv.assigned_to) if conv.assigned_to else None,
                "message_id": str(msg.id),
                "delivery_status": msg.delivery_status,
            },
        )
        return True, False

    if result.retryable and not is_final_attempt:
        return False, True

    msg.delivery_status = "failed"
    msg.failure_reason = result.failure_reason or "Unknown platform delivery error"
    await db.commit()
    await publish_sse_event(
        str(business_id),
        {
            "id": f"status_{msg.id}_failed",
            "type": "message.status_updated",
            "business_id": str(business_id),
            "conversation_id": str(conv.id),
            "assigned_to": str(conv.assigned_to) if conv.assigned_to else None,
            "message_id": str(msg.id),
            "delivery_status": "failed",
            "failure_reason": msg.failure_reason,
        },
    )
    return False, False
