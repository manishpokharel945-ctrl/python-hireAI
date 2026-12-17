"""API tests for all authentication endpoints including failure paths."""

from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import pytest
from httpx import AsyncClient



async def _register_and_login(
    client: AsyncClient,
    email: str = "user@example.com",
    password: str = "StrongPass123",
    full_name: str = "Test User",
) -> tuple[str, dict]:
    reg = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, "full_name": full_name},
    )
    assert reg.status_code == 201, reg.text
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert login.status_code == 200, login.text
    return login.json()["access_token"], reg.json()


@pytest.mark.asyncio
class TestAuthEndpoints:
    async def test_health_endpoint(self, client: AsyncClient):
        res = await client.get("/health")
        assert res.status_code == 200
        assert res.json() == {"status": "healthy"}
        assert "X-Request-ID" in res.headers
        assert res.headers["X-Content-Type-Options"] == "nosniff"
        assert res.headers["X-Frame-Options"] == "DENY"

    async def test_register_success_and_duplicate_conflict(self, client: AsyncClient):
        res = await client.post(
            "/api/v1/auth/register",
            json={
                "email": "Owner@Example.com",
                "password": "Password123",
                "full_name": "Test Owner",
            },
        )
        assert res.status_code == 201
        assert res.json()["email"] == "owner@example.com"

        dup = await client.post(
            "/api/v1/auth/register",
            json={
                "email": "owner@example.com",
                "password": "Password123",
                "full_name": "Duplicate",
            },
        )
        assert dup.status_code == 409
        assert dup.json()["error"]["code"] == "CONFLICT"

    async def test_register_weak_password_rejected(self, client: AsyncClient):
        res = await client.post(
            "/api/v1/auth/register",
            json={
                "email": "weak@example.com",
                "password": "onlyletters",
                "full_name": "Weak Pass",
            },
        )
        assert res.status_code == 422
        assert res.json()["error"]["code"] == "VALIDATION_ERROR"

    async def test_login_wrong_password_and_bruteforce_lockout(self, client: AsyncClient):
        await client.post(
            "/api/v1/auth/register",
            json={
                "email": "locktest@example.com",
                "password": "ValidPassword1",
                "full_name": "Lock Test",
            },
        )

        # 4 failed attempts return 401
        for _ in range(4):
            res = await client.post(
                "/api/v1/auth/login",
                json={"email": "locktest@example.com", "password": "WrongPassword1"},
            )
            assert res.status_code == 401
            assert res.json()["error"]["code"] == "AUTH_REQUIRED"

        # 5th failed attempt triggers lockout (429 RATE_LIMITED)
        res5 = await client.post(
            "/api/v1/auth/login",
            json={"email": "locktest@example.com", "password": "WrongPassword1"},
        )
        assert res5.status_code == 429
        assert res5.json()["error"]["code"] == "RATE_LIMITED"

        # Even valid password is locked out during cooldown
        res6 = await client.post(
            "/api/v1/auth/login",
            json={"email": "locktest@example.com", "password": "ValidPassword1"},
        )
        assert res6.status_code == 429

    async def test_me_requires_valid_token_and_rejects_expired(
        self, client: AsyncClient
    ):
        # Unauthenticated
        res = await client.get("/api/v1/auth/me")
        assert res.status_code == 401

        # Invalid token
        res_bad = await client.get(
            "/api/v1/auth/me", headers={"Authorization": "Bearer invalid.jwt.token"}
        )
        assert res_bad.status_code == 401
        assert res_bad.json()["error"]["code"] == "AUTH_INVALID_TOKEN"

        # Expired token
        token, user = await _register_and_login(client, email="me@example.com")
        res_ok = await client.get(
            "/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"}
        )
        assert res_ok.status_code == 200
        assert res_ok.json()["email"] == "me@example.com"

        import jwt as pyjwt
        from app.core.config import get_settings

        settings = get_settings()
        expired_jwt = pyjwt.encode(
            {
                "sub": user["id"],
                "iat": datetime.now(timezone.utc) - timedelta(hours=2),
                "exp": datetime.now(timezone.utc) - timedelta(hours=1),
                "jti": "expired-jti",
                "type": "access",
            },
            settings.jwt_secret_key,
            algorithm=settings.jwt_algorithm,
        )
        res_exp = await client.get(
            "/api/v1/auth/me", headers={"Authorization": f"Bearer {expired_jwt}"}
        )
        assert res_exp.status_code == 401
        assert res_exp.json()["error"]["code"] == "AUTH_TOKEN_EXPIRED"

    async def test_refresh_rotation_csrf_and_reuse_detection(
        self, client: AsyncClient
    ):
        await _register_and_login(client, email="refresh@example.com")
        old_refresh = client.cookies.get("refresh_token")
        csrf_token = client.cookies.get("csrf_token")
        assert old_refresh is not None
        assert csrf_token is not None

        # Missing CSRF header fails
        no_csrf = await client.post("/api/v1/auth/refresh")
        assert no_csrf.status_code == 403

        # Valid refresh rotates token
        res = await client.post(
            "/api/v1/auth/refresh", headers={"X-CSRF-Token": csrf_token}
        )
        assert res.status_code == 200
        new_refresh = client.cookies.get("refresh_token")
        new_csrf = client.cookies.get("csrf_token")
        assert new_refresh and new_refresh != old_refresh

        # Replaying old refresh token triggers family revocation!
        client.cookies.set("refresh_token", old_refresh)
        replay = await client.post(
            "/api/v1/auth/refresh", headers={"X-CSRF-Token": new_csrf or ""}
        )
        assert replay.status_code == 401
        assert replay.json()["error"]["code"] == "AUTH_REFRESH_REUSE"

        # Now even the rotated token from that family is revoked
        client.cookies.set("refresh_token", new_refresh)
        after_reuse = await client.post(
            "/api/v1/auth/refresh", headers={"X-CSRF-Token": new_csrf or ""}
        )
        assert after_reuse.status_code == 401

    async def test_logout_and_logout_all(self, client: AsyncClient):
        token, _ = await _register_and_login(client, email="logout@example.com")
        csrf = client.cookies.get("csrf_token") or ""

        res = await client.post(
            "/api/v1/auth/logout", headers={"X-CSRF-Token": csrf}
        )
        assert res.status_code == 200

        # Refresh after logout fails
        res_ref = await client.post(
            "/api/v1/auth/refresh", headers={"X-CSRF-Token": csrf}
        )
        assert res_ref.status_code == 401

        # Login again and test logout-all
        login2 = await client.post(
            "/api/v1/auth/login",
            json={"email": "logout@example.com", "password": "StrongPass123"},
        )
        token2 = login2.json()["access_token"]
        res_all = await client.post(
            "/api/v1/auth/logout-all", headers={"Authorization": f"Bearer {token2}"}
        )
        assert res_all.status_code == 200

    async def test_change_password(self, client: AsyncClient):
        token, _ = await _register_and_login(client, email="pwchange@example.com")

        # Wrong current password
        bad = await client.post(
            "/api/v1/auth/change-password",
            headers={"Authorization": f"Bearer {token}"},
            json={"current_password": "Wrong123", "new_password": "NewStrongPassword1"},
        )
        assert bad.status_code == 401

        # Correct current password
        ok = await client.post(
            "/api/v1/auth/change-password",
            headers={"Authorization": f"Bearer {token}"},
            json={"current_password": "StrongPass123", "new_password": "NewStrongPassword1"},
        )
        assert ok.status_code == 200

        # Old password no longer works
        old_login = await client.post(
            "/api/v1/auth/login",
            json={"email": "pwchange@example.com", "password": "StrongPass123"},
        )
        assert old_login.status_code == 401

        # New password works
        new_login = await client.post(
            "/api/v1/auth/login",
            json={"email": "pwchange@example.com", "password": "NewStrongPassword1"},
        )
        assert new_login.status_code == 200

    async def test_forgot_reset_password_and_verify_email(self, client: AsyncClient):
        captured_urls: list[str] = []

        class _FakeEmailBackend:
            async def send(self, to: str, subject: str, body_text: str, body_html=None):
                captured_urls.append(body_text)
                return True

        with patch("app.services.auth.get_email_backend", return_value=_FakeEmailBackend()):
            await client.post(
                "/api/v1/auth/register",
                json={
                    "email": "reset@example.com",
                    "password": "StrongPass123",
                    "full_name": "Reset User",
                },
            )
            verify_body = captured_urls[-1]
            verify_token = verify_body.split("token=")[1].split()[0]

            # Verify email
            ver_res = await client.post(
                "/api/v1/auth/verify-email", json={"token": verify_token}
            )
            assert ver_res.status_code == 200

            # Unknown email forgot-password still returns 200 (no enumeration)
            unk = await client.post(
                "/api/v1/auth/forgot-password", json={"email": "nobody@example.com"}
            )
            assert unk.status_code == 200

            # Real email forgot-password
            fp = await client.post(
                "/api/v1/auth/forgot-password", json={"email": "reset@example.com"}
            )
            assert fp.status_code == 200
            reset_body = captured_urls[-1]
            reset_token = reset_body.split("token=")[1].split()[0]

            # Reset password
            rp = await client.post(
                "/api/v1/auth/reset-password",
                json={"token": reset_token, "new_password": "ResetPassword99"},
            )
            assert rp.status_code == 200

            # Login with new password succeeds
            login = await client.post(
                "/api/v1/auth/login",
                json={"email": "reset@example.com", "password": "ResetPassword99"},
            )
            assert login.status_code == 200

    async def test_google_auth_config_and_unconfigured_url(self, client: AsyncClient):
        cfg_res = await client.get("/api/v1/auth/google/config")
        assert cfg_res.status_code == 200
        assert cfg_res.json()["enabled"] is False

        url_res = await client.get("/api/v1/auth/google/url")
        assert url_res.status_code == 422

    async def test_google_oauth_new_user_and_existing_user_linking(self, client: AsyncClient):
        from types import SimpleNamespace

        fake_settings = SimpleNamespace(
            google_client_id="test-google-client-id",
            google_client_secret="test-google-client-secret",
            google_redirect_uri="http://localhost:5173/auth/google/callback",
            google_oauth_enabled=True,
        )

        class _FakeResponse:
            def __init__(self, status_code: int, payload: dict):
                self.status_code = status_code
                self._payload = payload
                self.text = str(payload)

            def json(self):
                return self._payload

        userinfo_payload = {
            "sub": "google-sub-12345",
            "email": "laptopuser@gmail.com",
            "email_verified": True,
            "name": "Laptop Google User",
            "picture": "https://lh3.googleusercontent.com/avatar.png",
        }

        class _FakeAsyncClient:
            def __init__(self, *args, **kwargs):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                return False

            async def post(self, url, data=None, **kwargs):
                return _FakeResponse(200, {"access_token": "google-access-token"})

            async def get(self, url, headers=None, **kwargs):
                return _FakeResponse(200, userinfo_payload)

        with (
            patch("app.api.v1.auth.get_settings", return_value=fake_settings),
            patch("app.services.auth.get_settings", return_value=fake_settings),
            patch("app.services.auth.httpx.AsyncClient", _FakeAsyncClient),
        ):
            cfg_res = await client.get("/api/v1/auth/google/config")
            assert cfg_res.status_code == 200
            assert cfg_res.json()["enabled"] is True

            url_res = await client.get("/api/v1/auth/google/url")
            assert url_res.status_code == 200
            url_data = url_res.json()
            assert "accounts.google.com/o/oauth2/v2/auth" in url_data["url"]
            assert "prompt=select_account" in url_data["url"]
            state = url_data["state"]

            cb_res = await client.post(
                "/api/v1/auth/google/callback",
                json={"code": "google-auth-code", "state": state},
            )
            assert cb_res.status_code == 200
            token_data = cb_res.json()
            assert "access_token" in token_data
            assert "refresh_token" in cb_res.cookies
            assert "csrf_token" in cb_res.cookies

            # /auth/me works with the issued token
            me_res = await client.get(
                "/api/v1/auth/me",
                headers={"Authorization": f"Bearer {token_data['access_token']}"},
            )
            assert me_res.status_code == 200
            me_data = me_res.json()
            assert me_data["email"] == "laptopuser@gmail.com"
            assert me_data["full_name"] == "Laptop Google User"
            assert me_data["email_verified_at"] is not None

            # Reusing the same state is rejected (single-use)
            reuse_res = await client.post(
                "/api/v1/auth/google/callback",
                json={"code": "google-auth-code", "state": state},
            )
            assert reuse_res.status_code == 401

            # Unverified Google email is rejected
            userinfo_payload["email_verified"] = False
            url_res2 = await client.get("/api/v1/auth/google/url")
            state2 = url_res2.json()["state"]
            unverified_res = await client.post(
                "/api/v1/auth/google/callback",
                json={"code": "google-auth-code", "state": state2},
            )
            assert unverified_res.status_code == 401

            # Existing email/password user gets linked to Google account
            userinfo_payload["email_verified"] = True
            userinfo_payload["sub"] = "google-sub-99999"
            userinfo_payload["email"] = "existing@example.com"
            await client.post(
                "/api/v1/auth/register",
                json={
                    "email": "existing@example.com",
                    "password": "StrongPass123",
                    "full_name": "Existing User",
                },
            )
            url_res3 = await client.get("/api/v1/auth/google/url")
            state3 = url_res3.json()["state"]
            link_res = await client.post(
                "/api/v1/auth/google/callback",
                json={"code": "google-auth-code", "state": state3},
            )
            assert link_res.status_code == 200
            me_linked = await client.get(
                "/api/v1/auth/me",
                headers={"Authorization": f"Bearer {link_res.json()['access_token']}"},
            )
            assert me_linked.status_code == 200
            assert me_linked.json()["email"] == "existing@example.com"
            assert me_linked.json()["email_verified_at"] is not None
