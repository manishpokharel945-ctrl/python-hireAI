"""Unit tests for token rotation, log redaction, MockAdapter production guard, and messaging window."""

from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from cryptography.fernet import Fernet
from pydantic import ValidationError as PydanticValidationError

from app.core.config import Settings, get_settings
from app.core.exceptions import NotImplementedForPlatformError
from app.core.logging import REDACTED, redact_sensitive_processor
from app.core.security import decrypt_token, encrypt_token, rotate_encrypted_token
from app.integrations.social.base import compute_window_status
from app.integrations.social.registry import get_adapter
from app.models.domain import SocialAccount
from app.schemas.social import SocialAccountResponse
from app.services.social import serialize_social_account


class TestTokenEncryptionAndRotation:
    def test_encrypt_decrypt_roundtrip_and_key_rotation(self, monkeypatch):
        key1 = Fernet.generate_key().decode()
        key2 = Fernet.generate_key().decode()

        monkeypatch.setenv("TOKEN_ENCRYPTION_KEY", key1)
        monkeypatch.setenv("TOKEN_ENCRYPTION_KEY_ID", "key-001")
        monkeypatch.setenv("TOKEN_ENCRYPTION_PREVIOUS_KEYS", "")
        get_settings.cache_clear()

        ciphertext_v1 = encrypt_token("EAA_secret_page_token_12345")
        assert ciphertext_v1.startswith("key-001:")
        assert decrypt_token(ciphertext_v1) == "EAA_secret_page_token_12345"

        # Rotate to key-002 while keeping key-001 in PREVIOUS_KEYS
        monkeypatch.setenv("TOKEN_ENCRYPTION_KEY", key2)
        monkeypatch.setenv("TOKEN_ENCRYPTION_KEY_ID", "key-002")
        monkeypatch.setenv("TOKEN_ENCRYPTION_PREVIOUS_KEYS", f"key-001:{key1}")
        get_settings.cache_clear()

        # Old ciphertext still decrypts seamlessly
        assert decrypt_token(ciphertext_v1) == "EAA_secret_page_token_12345"

        # Rotate ciphertext forward to key-002
        ciphertext_v2, rotated = rotate_encrypted_token(ciphertext_v1)
        assert rotated is True
        assert ciphertext_v2.startswith("key-002:")
        assert decrypt_token(ciphertext_v2) == "EAA_secret_page_token_12345"

        # Already on active key -> no-op
        same, rotated_again = rotate_encrypted_token(ciphertext_v2)
        assert rotated_again is False
        assert same == ciphertext_v2

        get_settings.cache_clear()


class TestLogRedactionFilter:
    def test_redacts_tokens_and_sensitive_keys(self):
        event = {
            "event": "oauth_exchange",
            "access_token": "super_secret_token",
            "refresh_token": "refresh_secret",
            "nested": {
                "authorization": "Bearer eyJhbGciOi.payload.sig",
                "url": "https://graph.facebook.com/me?access_token=EAABsbCS1234567890ABCDEF&fields=id",
            },
            "raw_msg": "Token EAABsbCS1234567890ABCDEF leaked and IGQ1234567890ABCDEFGH",
        }
        cleaned = redact_sensitive_processor(None, "info", event)
        assert cleaned["access_token"] == REDACTED
        assert cleaned["refresh_token"] == REDACTED
        assert cleaned["nested"]["authorization"] == REDACTED
        assert "EAABsbCS" not in cleaned["nested"]["url"]
        assert "EAABsbCS" not in cleaned["raw_msg"]
        assert "IGQ12345" not in cleaned["raw_msg"]


class TestNoTokensInSocialResponses:
    def test_social_account_response_never_contains_token_fields(self):
        acc = SocialAccount(
            id=uuid4(),
            business_id=uuid4(),
            platform="facebook",
            platform_account_id="123456",
            display_name="Test Page",
            username="testpage",
            access_token_encrypted="key-001:secret_cipher_xyz",
            refresh_token_encrypted="key-001:refresh_cipher_xyz",
            scopes_granted="pages_show_list,pages_messaging",
            status="connected",
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )
        serialized = serialize_social_account(acc)
        schema_json = SocialAccountResponse(**serialized).model_dump_json()
        assert "secret_cipher_xyz" not in schema_json
        assert "refresh_cipher_xyz" not in schema_json
        assert "access_token" not in schema_json
        assert "refresh_token" not in schema_json


class TestProductionGuardAndStubs:
    def test_production_rejects_mock_adapter_at_config_validation(self):
        with pytest.raises(PydanticValidationError):
            Settings(
                app_env="production",
                enable_mock_social_adapter=True,
                secret_key="a" * 32,
                jwt_secret_key="b" * 32,
            )

    def test_mock_adapter_not_registered_in_production(self, monkeypatch):
        monkeypatch.setenv("APP_ENV", "production")
        monkeypatch.setenv("ENABLE_MOCK_SOCIAL_ADAPTER", "false")
        get_settings.cache_clear()
        try:
            with pytest.raises(NotImplementedForPlatformError):
                get_adapter("mock")
        finally:
            get_settings.cache_clear()

    @pytest.mark.asyncio
    async def test_coming_soon_stubs_raise_not_implemented(self):
        for platform in ("whatsapp", "tiktok", "linkedin"):
            adapter = get_adapter(platform)
            assert adapter.capabilities().coming_soon is True
            with pytest.raises(NotImplementedForPlatformError):
                await adapter.send_message(None, "123", "hi")


class TestMessagingWindowBoundaries:
    def test_inside_exactly_at_and_outside_24h_window(self):
        now = datetime.now(timezone.utc)

        # Inside 24h
        w_in = compute_window_status(now - timedelta(hours=23, minutes=59))
        assert w_in.is_open is True

        # Exactly at 24h boundary (explicit expires_at = now + 1s vs past)
        w_exact = compute_window_status(None, explicit_expires_at=now + timedelta(seconds=1))
        assert w_exact.is_open is True

        # Outside 24h
        w_out = compute_window_status(now - timedelta(hours=24, minutes=1))
        assert w_out.is_open is False
        assert w_out.window_type == "closed"

        # Ad referral 7-day window
        w_ad = compute_window_status(now - timedelta(days=5), window_type="ad_7d")
        assert w_ad.is_open is True
