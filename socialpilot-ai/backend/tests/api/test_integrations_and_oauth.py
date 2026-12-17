"""API tests for Meta OAuth state, account selection, uniqueness, disconnect, and health."""

from unittest.mock import patch

import httpx
import pytest
from cryptography.fernet import Fernet
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.domain import SocialAccount, Subscription, SubscriptionPlan


@pytest.fixture(autouse=True)
def _configure_meta_and_encryption(monkeypatch):
    fkey = Fernet.generate_key().decode()
    monkeypatch.setenv("TOKEN_ENCRYPTION_KEY", fkey)
    monkeypatch.setenv("TOKEN_ENCRYPTION_KEY_ID", "key-001")
    monkeypatch.setenv("META_APP_ID", "meta_test_app_id")
    monkeypatch.setenv("META_APP_SECRET", "meta_test_app_secret")
    monkeypatch.setenv("META_WEBHOOK_VERIFY_TOKEN", "verify_secret_123")
    monkeypatch.setenv("META_REDIRECT_URI", "http://localhost:5173/social-accounts/callback/meta")
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("ENABLE_MOCK_SOCIAL_ADAPTER", "true")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


async def _setup_owner_and_biz(
    client: AsyncClient, db_session: AsyncSession, email: str, biz_name: str, plan_code: str = "growth"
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
    biz_res = await client.post(
        "/api/v1/businesses",
        headers={"Authorization": f"Bearer {token}"},
        json={"name": biz_name},
    )
    biz = biz_res.json()

    if plan_code != "starter":
        from uuid import UUID
        plan = (
            await db_session.execute(
                select(SubscriptionPlan).where(SubscriptionPlan.code == plan_code)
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
class TestMetaOAuthAndSocialAccounts:
    async def test_oauth_state_validation_and_user_denied(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        token, biz = await _setup_owner_and_biz(client, db_session, "oauth@test.com", "OAuth Biz")
        headers = {"Authorization": f"Bearer {token}", "X-Business-ID": biz["id"]}

        # Connect generates auth url + state
        conn = await client.post("/api/v1/integrations/meta/connect?platform=facebook", headers=headers)
        assert conn.status_code == 200
        state = conn.json()["state"]
        assert "meta_test_app_id" in conn.json()["authorization_url"]

        # User denied
        denied = await client.get(
            f"/api/v1/integrations/meta/callback?error=access_denied&state={state}",
            headers=headers,
        )
        assert denied.status_code == 400
        assert denied.json()["error"]["code"] == "OAUTH_ACCESS_DENIED"

        # Tampered / missing / invalid state rejected
        bad_state = await client.get(
            "/api/v1/integrations/meta/callback?code=abc&state=tampered_state",
            headers=headers,
        )
        assert bad_state.status_code == 422

        missing = await client.get("/api/v1/integrations/meta/callback", headers=headers)
        assert missing.status_code == 422

    async def test_meta_oauth_full_flow_and_cross_business_uniqueness(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        token_a, biz_a = await _setup_owner_and_biz(client, db_session, "metaa@test.com", "Biz A")
        token_b, biz_b = await _setup_owner_and_biz(client, db_session, "metab@test.com", "Biz B")
        headers_a = {"Authorization": f"Bearer {token_a}", "X-Business-ID": biz_a["id"]}
        headers_b = {"Authorization": f"Bearer {token_b}", "X-Business-ID": biz_b["id"]}

        # Recorded HTTP responses for Meta Graph API
        def _fake_meta_handler(request: httpx.Request) -> httpx.Response:
            url = str(request.url)
            if "/oauth/access_token" in url and "fb_exchange_token" not in url:
                return httpx.Response(200, json={"access_token": "short_tok", "expires_in": 3600})
            if "/oauth/access_token" in url and "fb_exchange_token" in url:
                return httpx.Response(200, json={"access_token": "long_tok", "expires_in": 5184000})
            if "/me/permissions" in url:
                return httpx.Response(
                    200,
                    json={
                        "data": [
                            {"permission": "pages_show_list", "status": "granted"},
                            {"permission": "pages_manage_metadata", "status": "granted"},
                            {"permission": "pages_messaging", "status": "granted"},
                            {"permission": "instagram_basic", "status": "granted"},
                            {"permission": "instagram_manage_messages", "status": "granted"},
                        ]
                    },
                )
            if "/me/accounts" in url:
                return httpx.Response(
                    200,
                    json={
                        "data": [
                            {
                                "id": "page_999",
                                "name": "Kathmandu Boutique",
                                "username": "ktmboutique",
                                "access_token": "page_secret_token_999",
                                "instagram_business_account": {
                                    "id": "ig_888",
                                    "name": "Kathmandu Boutique IG",
                                    "username": "ktm.ig",
                                },
                            },
                            {
                                "id": "page_no_ig",
                                "name": "Page Without IG",
                                "access_token": "page_secret_token_no_ig",
                            },
                        ]
                    },
                )
            if "/subscribed_apps" in url and request.method == "POST":
                return httpx.Response(200, json={"success": True})
            if "/subscribed_apps" in url and request.method == "DELETE":
                return httpx.Response(200, json={"success": True})
            if "/page_999" in url:
                return httpx.Response(
                    401,
                    json={"error": {"code": 190, "message": "Token has been revoked"}},
                )
            return httpx.Response(404, json={"error": {"message": "Not mocked"}})

        real_async_client = httpx.AsyncClient

        def _mocked_client(*args, **kwargs):
            kwargs["transport"] = httpx.MockTransport(_fake_meta_handler)
            return real_async_client(*args, **kwargs)

        with patch("app.integrations.social.meta.httpx.AsyncClient", side_effect=_mocked_client):
            conn_a = await client.post("/api/v1/integrations/meta/connect", headers=headers_a)
            state_a = conn_a.json()["state"]

            cb_a = await client.get(
                f"/api/v1/integrations/meta/callback?code=authcode&state={state_a}",
                headers=headers_a,
            )
            assert cb_a.status_code == 200, cb_a.text
            cb_data = cb_a.json()
            assert len(cb_data["accounts"]) == 2
            assert cb_data["accounts"][1]["warning"] is not None  # No IG warning

            # Reusing same OAuth state fails
            reuse = await client.get(
                f"/api/v1/integrations/meta/callback?code=authcode&state={state_a}",
                headers=headers_a,
            )
            assert reuse.status_code == 422

            # Select both FB Page and IG Professional account
            sel = await client.post(
                "/api/v1/integrations/meta/accounts/select",
                headers=headers_a,
                json={
                    "selection_token": cb_data["selection_token"],
                    "accounts": [
                        {"platform": "facebook", "platform_account_id": "page_999"},
                        {"platform": "instagram", "platform_account_id": "ig_888"},
                    ],
                },
            )
            assert sel.status_code == 200, sel.text
            assert len(sel.json()) == 2

            # Verify tokens never appear in list response
            listed = await client.get("/api/v1/social-accounts", headers=headers_a)
            assert listed.status_code == 200
            assert "page_secret_token_999" not in listed.text
            assert "access_token" not in listed.text
            fb_id = next(a["id"] for a in listed.json()["items"] if a["platform"] == "facebook")

            # Live check sees revoked token (code 190) -> updates status to 'revoked'
            chk = await client.post(f"/api/v1/social-accounts/{fb_id}/check", headers=headers_a)
            assert chk.status_code == 200
            assert chk.json()["status"] == "revoked"

            # Business B trying to connect the same page_999 is blocked
            conn_b = await client.post("/api/v1/integrations/meta/connect", headers=headers_b)
            cb_b = await client.get(
                f"/api/v1/integrations/meta/callback?code=authcode&state={conn_b.json()['state']}",
                headers=headers_b,
            )
            assert cb_b.json()["accounts"][0]["already_connected_elsewhere"] is True
            conflict = await client.post(
                "/api/v1/integrations/meta/accounts/select",
                headers=headers_b,
                json={
                    "selection_token": cb_b.json()["selection_token"],
                    "accounts": [{"platform": "facebook", "platform_account_id": "page_999"}],
                },
            )
            assert conflict.status_code == 409
            assert conflict.json()["error"]["code"] == "SOCIAL_ACCOUNT_ALREADY_CONNECTED"

            # Disconnect wipes stored token
            disc = await client.delete(f"/api/v1/social-accounts/{fb_id}", headers=headers_a)
            assert disc.status_code == 200
            row = (
                await db_session.execute(
                    select(SocialAccount).where(SocialAccount.id == __import__("uuid").UUID(fb_id))
                )
            ).scalar_one()
            assert row.status == "disconnected"
            assert row.access_token_encrypted is None
