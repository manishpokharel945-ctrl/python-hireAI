"""Unit tests for password hashing and token logic."""

from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

# Set env vars before importing app modules
import os
os.environ.setdefault("SECRET_KEY", "test-secret-key-must-be-at-least-32-chars-long")
os.environ.setdefault("JWT_SECRET_KEY", "test-jwt-secret-key-must-be-at-least-32-chars-long")
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://x:x@localhost/x")
os.environ.setdefault("DATABASE_URL_SYNC", "postgresql://x:x@localhost/x")
os.environ.setdefault("APP_ENV", "development")

from app.core.security import (
    create_access_token,
    decode_access_token,
    generate_refresh_token,
    generate_secure_token,
    hash_password,
    hash_token,
    password_needs_rehash,
    verify_password,
)


class TestPasswordHashing:
    """Test Argon2id password hashing."""

    def test_hash_password_produces_argon2_hash(self):
        hashed = hash_password("MySecureP@ssw0rd")
        assert hashed.startswith("$argon2id$")

    def test_verify_correct_password(self):
        hashed = hash_password("correct-password")
        assert verify_password("correct-password", hashed) is True

    def test_verify_wrong_password(self):
        hashed = hash_password("correct-password")
        assert verify_password("wrong-password", hashed) is False

    def test_different_passwords_produce_different_hashes(self):
        h1 = hash_password("password1")
        h2 = hash_password("password2")
        assert h1 != h2

    def test_same_password_produces_different_hashes(self):
        """Due to random salt, same password → different hash."""
        h1 = hash_password("same-password")
        h2 = hash_password("same-password")
        assert h1 != h2
        assert verify_password("same-password", h1)
        assert verify_password("same-password", h2)

    def test_empty_password_returns_false(self):
        hashed = hash_password("real-password")
        assert verify_password("", hashed) is False

    def test_verify_with_invalid_hash_returns_false(self):
        assert verify_password("password", "not-a-valid-hash") is False

    def test_password_needs_rehash(self):
        hashed = hash_password("password")
        # With current settings it should NOT need rehash
        assert password_needs_rehash(hashed) is False


class TestJWT:
    """Test JWT access token creation and validation."""

    def test_create_and_decode_token(self):
        user_id = str(uuid4())
        token = create_access_token(user_id)
        payload = decode_access_token(token)
        assert payload["sub"] == user_id
        assert payload["type"] == "access"

    def test_token_contains_required_claims(self):
        user_id = str(uuid4())
        token = create_access_token(user_id, is_platform_admin=True)
        payload = decode_access_token(token)
        assert "sub" in payload
        assert "iat" in payload
        assert "exp" in payload
        assert "jti" in payload
        assert payload["is_platform_admin"] is True

    def test_expired_token_raises(self):
        import jwt as pyjwt
        from app.core.config import get_settings
        settings = get_settings()
        payload = {
            "sub": str(uuid4()),
            "iat": datetime.now(timezone.utc) - timedelta(hours=2),
            "exp": datetime.now(timezone.utc) - timedelta(hours=1),
            "jti": str(uuid4()),
            "type": "access",
        }
        token = pyjwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)
        with pytest.raises(pyjwt.ExpiredSignatureError):
            decode_access_token(token)

    def test_invalid_token_raises(self):
        import jwt as pyjwt
        with pytest.raises(pyjwt.PyJWTError):
            decode_access_token("not.a.valid.token")

    def test_wrong_token_type_raises(self):
        import jwt as pyjwt
        from app.core.config import get_settings
        settings = get_settings()
        payload = {
            "sub": str(uuid4()),
            "iat": datetime.now(timezone.utc),
            "exp": datetime.now(timezone.utc) + timedelta(hours=1),
            "jti": str(uuid4()),
            "type": "refresh",  # Wrong type
        }
        token = pyjwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)
        with pytest.raises(pyjwt.InvalidTokenError):
            decode_access_token(token)


class TestRefreshTokens:
    """Test refresh token generation and hashing."""

    def test_generate_refresh_token_is_unique(self):
        t1 = generate_refresh_token()
        t2 = generate_refresh_token()
        assert t1 != t2
        assert len(t1) > 40  # Sufficiently long

    def test_hash_token_is_deterministic(self):
        token = "test-token-value"
        h1 = hash_token(token)
        h2 = hash_token(token)
        assert h1 == h2

    def test_different_tokens_different_hashes(self):
        h1 = hash_token("token-a")
        h2 = hash_token("token-b")
        assert h1 != h2


class TestSecureTokens:
    """Test secure token generation for resets/verification."""

    def test_generate_secure_token_is_unique(self):
        t1 = generate_secure_token()
        t2 = generate_secure_token()
        assert t1 != t2
        assert len(t1) > 30


class TestPermissions:
    """Test permission resolution."""

    def test_owner_has_all_permissions(self):
        from app.core.dependencies import resolve_permissions, OWNER_PERMISSIONS
        perms = resolve_permissions("owner")
        assert set(perms) == set(OWNER_PERMISSIONS)

    def test_staff_default_permissions(self):
        from app.core.dependencies import resolve_permissions, DEFAULT_STAFF_PERMISSIONS
        perms = resolve_permissions("staff")
        assert set(perms) == set(DEFAULT_STAFF_PERMISSIONS)

    def test_staff_custom_grant(self):
        from app.core.dependencies import resolve_permissions
        perms = resolve_permissions("staff", {"granted": ["content.approve", "inbox.assign"]})
        assert "content.approve" in perms
        assert "inbox.assign" in perms

    def test_staff_custom_revoke(self):
        from app.core.dependencies import resolve_permissions
        perms = resolve_permissions("staff", {"revoked": ["content.create"]})
        assert "content.create" not in perms

    def test_staff_grant_and_revoke(self):
        from app.core.dependencies import resolve_permissions
        perms = resolve_permissions("staff", {
            "granted": ["content.approve"],
            "revoked": ["content.edit"],
        })
        assert "content.approve" in perms
        assert "content.edit" not in perms
