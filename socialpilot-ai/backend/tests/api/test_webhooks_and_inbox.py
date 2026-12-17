"""API & integration tests for webhooks, deduplication, inbox RBAC, state machine, and outbound send."""

import hashlib
import hmac
import json
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from uuid import UUID

import pytest
from cryptography.fernet import Fernet
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.domain import (
    Conversation,
    Message,
    SocialAccount,
    Subscription,
    SubscriptionPlan,
    WebhookEvent,
)
from app.services.inbox import dispatch_outbound_message_async
from app.services.webhook import WebhookService


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setenv("TOKEN_ENCRYPTION_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("TOKEN_ENCRYPTION_KEY_ID", "key-001")
    monkeypatch.setenv("META_APP_ID", "app_123")
    monkeypatch.setenv("META_APP_SECRET", "super_secret_app")
    monkeypatch.setenv("META_WEBHOOK_VERIFY_TOKEN", "verify_tok_999")
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("ENABLE_MOCK_SOCIAL_ADAPTER", "true")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _sign_meta_body(raw_body: bytes, secret: str = "super_secret_app") -> str:
    sig = hmac.new(secret.encode(), raw_body, hashlib.sha256).hexdigest()
    return f"sha256={sig}"


async def _bootstrap_business(
    client: AsyncClient, db_session: AsyncSession, email: str, biz_name: str
) -> tuple[str, dict]:
    await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "Password123", "full_name": "Owner"},
    )
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "Password123"},
    )
    token = login.json()["access_token"]
    biz = (
        await client.post(
            "/api/v1/businesses",
            headers={"Authorization": f"Bearer {token}"},
            json={"name": biz_name},
        )
    ).json()

    plan = (
        await db_session.execute(
            select(SubscriptionPlan).where(SubscriptionPlan.code == "growth")
        )
    ).scalar_one()
    sub = (
        await db_session.execute(
            select(Subscription).where(Subscription.business_id == UUID(biz["id"]))
        )
    ).scalar_one()
    sub.plan_id = plan.id
    await db_session.commit()
    return token, biz


@pytest.mark.asyncio
class TestWebhooksAndDeduplication:
    async def test_webhook_handshake_and_signature_verification(self, client: AsyncClient):
        ok = await client.get(
            "/api/v1/webhooks/meta?hub.mode=subscribe&hub.verify_token=verify_tok_999&hub.challenge=12345"
        )
        assert ok.status_code == 200
        assert ok.text == "12345"

        bad = await client.get(
            "/api/v1/webhooks/meta?hub.mode=subscribe&hub.verify_token=wrong&hub.challenge=12345"
        )
        assert bad.status_code == 403

        # Invalid HMAC rejected with 401
        raw = b'{"object":"page","entry":[]}'
        bad_sig = await client.post(
            "/api/v1/webhooks/meta",
            content=raw,
            headers={"X-Hub-Signature-256": "sha256=deadbeef"},
        )
        assert bad_sig.status_code == 401

    async def test_duplicate_webhook_delivery_echo_and_out_of_order_receipts(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        token, biz = await _bootstrap_business(client, db_session, "wh@test.com", "WH Biz")
        # Seed a connected Facebook Page
        acc = SocialAccount(
            business_id=UUID(biz["id"]),
            platform="facebook",
            platform_account_id="fb_page_101",
            display_name="Shop Page",
            status="connected",
        )
        db_session.add(acc)
        await db_session.commit()

        inbound_payload = {
            "object": "page",
            "entry": [
                {
                    "id": "fb_page_101",
                    "messaging": [
                        {
                            "sender": {"id": "cust_psid_1"},
                            "recipient": {"id": "fb_page_101"},
                            "timestamp": 1700000000000,
                            "message": {"mid": "mid_inbound_1", "text": "नमस्ते दाइ"},
                        }
                    ],
                }
            ],
        }
        raw = json.dumps(inbound_payload).encode()
        sig = _sign_meta_body(raw)

        # Deliver same webhook twice
        r1 = await client.post("/api/v1/webhooks/meta", content=raw, headers={"X-Hub-Signature-256": sig})
        r2 = await client.post("/api/v1/webhooks/meta", content=raw, headers={"X-Hub-Signature-256": sig})
        assert r1.status_code == 200 and r1.json()["events"] == 1
        assert r2.status_code == 200 and r2.json()["events"] == 0  # Deduplicated!

        we = (await db_session.execute(select(WebhookEvent))).scalar_one()
        await WebhookService(db_session).process_webhook_event(we.id)

        msgs = list((await db_session.execute(select(Message))).scalars().all())
        assert len(msgs) == 1
        assert msgs[0].body == "नमस्ते दाइ"
        conv = (await db_session.execute(select(Conversation))).scalar_one()
        assert conv.unread_count == 1
        assert conv.status == "new"

        # Echo event from native Meta inbox -> stored once as outbound, unread_count stays 1
        echo_payload = {
            "object": "page",
            "entry": [
                {
                    "id": "fb_page_101",
                    "messaging": [
                        {
                            "sender": {"id": "fb_page_101"},
                            "recipient": {"id": "cust_psid_1"},
                            "timestamp": 1700000010000,
                            "message": {"mid": "mid_echo_1", "text": "Sent from Meta", "is_echo": True},
                        }
                    ],
                }
            ],
        }
        raw_echo = json.dumps(echo_payload).encode()
        await client.post(
            "/api/v1/webhooks/meta",
            content=raw_echo,
            headers={"X-Hub-Signature-256": _sign_meta_body(raw_echo)},
        )
        we_echo = (
            await db_session.execute(
                select(WebhookEvent).where(WebhookEvent.status == "received")
            )
        ).scalar_one()
        await WebhookService(db_session).process_webhook_event(we_echo.id)

        await db_session.refresh(conv)
        assert conv.unread_count == 1
        echo_msg = (
            await db_session.execute(
                select(Message).where(Message.platform_message_id == "mid_echo_1")
            )
        ).scalar_one()
        assert echo_msg.direction == "outbound"

        # Read receipt marks echo_msg as 'read', then late delivery receipt must NOT regress 'read' -> 'delivered'
        read_payload = {
            "object": "page",
            "entry": [
                {
                    "id": "fb_page_101",
                    "messaging": [
                        {
                            "sender": {"id": "cust_psid_1"},
                            "recipient": {"id": "fb_page_101"},
                            "read": {"watermark": 9999999999999},
                        }
                    ],
                }
            ],
        }
        raw_read = json.dumps(read_payload).encode()
        await client.post(
            "/api/v1/webhooks/meta",
            content=raw_read,
            headers={"X-Hub-Signature-256": _sign_meta_body(raw_read)},
        )
        we_read = (
            await db_session.execute(
                select(WebhookEvent).where(WebhookEvent.status == "received")
            )
        ).scalar_one()
        await WebhookService(db_session).process_webhook_event(we_read.id)
        await db_session.refresh(echo_msg)
        assert echo_msg.delivery_status == "read"

        # Out-of-order delayed delivery receipt
        deliv_payload = {
            "object": "page",
            "entry": [
                {
                    "id": "fb_page_101",
                    "messaging": [
                        {
                            "sender": {"id": "cust_psid_1"},
                            "recipient": {"id": "fb_page_101"},
                            "delivery": {"mids": ["mid_echo_1"], "watermark": 1700000015000},
                        }
                    ],
                }
            ],
        }
        raw_deliv = json.dumps(deliv_payload).encode()
        await client.post(
            "/api/v1/webhooks/meta",
            content=raw_deliv,
            headers={"X-Hub-Signature-256": _sign_meta_body(raw_deliv)},
        )
        we_deliv = (
            await db_session.execute(
                select(WebhookEvent).where(WebhookEvent.status == "received")
            )
        ).scalar_one()
        await WebhookService(db_session).process_webhook_event(we_deliv.id)
        await db_session.refresh(echo_msg)
        assert echo_msg.delivery_status == "read"  # Never regressed!


@pytest.mark.asyncio
class TestUnifiedInboxAndMockE2E:
    async def test_mock_e2e_idempotent_send_window_state_machine_and_rbac(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        owner_a_token, biz_a = await _bootstrap_business(client, db_session, "e2e_a@test.com", "Store A")
        owner_b_token, biz_b = await _bootstrap_business(client, db_session, "e2e_b@test.com", "Store B")
        headers_a = {"Authorization": f"Bearer {owner_a_token}", "X-Business-ID": biz_a["id"]}
        headers_b = {"Authorization": f"Bearer {owner_b_token}", "X-Business-ID": biz_b["id"]}

        # Connect Mock account on Business A
        mock_acc = (
            await client.post(
                "/api/v1/integrations/mock/connect",
                headers=headers_a,
                json={"display_name": "Himalayan Store", "username": "himalayan"},
            )
        ).json()
        assert mock_acc["is_mock"] is True

        # Simulate inbound Nepali message
        sim = await client.post(
            "/api/v1/integrations/mock/simulate-inbound",
            headers=headers_a,
            json={
                "social_account_id": mock_acc["id"],
                "sender_id": "cust_nepal_1",
                "body": "नमस्ते, डेलिभरी चार्ज कति हो?",
            },
        )
        assert sim.status_code == 200

        # Nepali search works
        convs = (
            await client.get("/api/v1/conversations?q=डेलिभरी", headers=headers_a)
        ).json()
        assert len(convs["items"]) == 1
        conv_id = convs["items"][0]["id"]

        # Business B cannot view, reply, or assign Business A's conversation
        assert (
            await client.get(f"/api/v1/conversations/{conv_id}", headers=headers_b)
        ).status_code == 404
        assert (
            await client.post(
                f"/api/v1/conversations/{conv_id}/messages",
                headers=headers_b,
                json={"body": "hack", "client_idempotency_key": "idem-hack-123"},
            )
        ).status_code == 404

        # Staff with assigned-only permission cannot see unassigned conversation
        with patch("app.services.team.get_email_backend") as mock_mail:
            sent_bodies = []
            class _Mail:
                async def send(self, to, subject, body_text, body_html=None):
                    sent_bodies.append(body_text)
                    return True
            mock_mail.return_value = _Mail()
            await client.post(
                "/api/v1/team/invite",
                headers=headers_a,
                json={"email": "inboxstaff@test.com", "role": "staff"},
            )
            inv_token = sent_bodies[-1].split("token=")[1].split()[0]
        await client.post(
            f"/api/v1/team/invitations/{inv_token}/accept",
            json={"full_name": "Inbox Staff", "password": "Password123"},
        )
        staff_token = (
            await client.post(
                "/api/v1/auth/login",
                json={"email": "inboxstaff@test.com", "password": "Password123"},
            )
        ).json()["access_token"]
        headers_staff = {"Authorization": f"Bearer {staff_token}", "X-Business-ID": biz_a["id"]}

        # Staff sees 0 conversations before assignment
        staff_convs = (await client.get("/api/v1/conversations", headers=headers_staff)).json()
        assert len(staff_convs["items"]) == 0

        # Idempotent staff reply (same key twice -> 1 message row)
        r1 = await client.post(
            f"/api/v1/conversations/{conv_id}/messages",
            headers=headers_a,
            json={"body": "काठमाडौं भित्र रु १०० छ।", "client_idempotency_key": "idem-key-0001"},
        )
        r2 = await client.post(
            f"/api/v1/conversations/{conv_id}/messages",
            headers=headers_a,
            json={"body": "काठमाडौं भित्र रु १०० छ।", "client_idempotency_key": "idem-key-0001"},
        )
        assert r1.status_code == 201
        assert r1.json()["id"] == r2.json()["id"]
        assert r1.json()["delivery_status"] == "queued"

        # Execute outbound dispatch worker logic -> becomes 'sent'
        ok, retry = await dispatch_outbound_message_async(
            db_session, UUID(biz_a["id"]), UUID(r1.json()["id"])
        )
        assert ok is True and retry is False

        msgs_res = (
            await client.get(f"/api/v1/conversations/{conv_id}/messages", headers=headers_a)
        ).json()
        sent_msg = next(m for m in msgs_res["items"] if m["id"] == r1.json()["id"])
        assert sent_msg["delivery_status"] == "sent"

        # State machine: resolve then attempt invalid transition resolved -> waiting_for_customer (409)
        res_ok = await client.patch(
            f"/api/v1/conversations/{conv_id}/status",
            headers=headers_a,
            json={"status": "resolved"},
        )
        assert res_ok.status_code == 200
        res_bad = await client.patch(
            f"/api/v1/conversations/{conv_id}/status",
            headers=headers_a,
            json={"status": "waiting_for_customer"},
        )
        assert res_bad.status_code == 409
        assert res_bad.json()["error"]["code"] == "INVALID_STATE_TRANSITION"

        # Closed messaging window blocks reply
        conv_obj = (
            await db_session.execute(
                select(Conversation).where(Conversation.id == UUID(conv_id))
            )
        ).scalar_one()
        conv_obj.last_inbound_at = datetime.now(timezone.utc) - timedelta(hours=25)
        conv_obj.messaging_window_expires_at = datetime.now(timezone.utc) - timedelta(hours=1)
        await db_session.commit()

        closed_reply = await client.post(
            f"/api/v1/conversations/{conv_id}/messages",
            headers=headers_a,
            json={"body": "Too late", "client_idempotency_key": "idem-closed-1"},
        )
        assert closed_reply.status_code == 422
        assert closed_reply.json()["error"]["code"] == "MESSAGING_WINDOW_CLOSED"
