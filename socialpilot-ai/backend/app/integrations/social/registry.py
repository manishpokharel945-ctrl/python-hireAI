"""Adapter registry mapping platform keys to adapter instances."""

from app.core.config import get_settings
from app.core.exceptions import NotFoundError, NotImplementedForPlatformError
from app.integrations.social.base import SocialPlatformAdapter
from app.integrations.social.meta import MetaFacebookAdapter, MetaInstagramAdapter
from app.integrations.social.stubs import (
    LinkedInStubAdapter,
    TikTokStubAdapter,
    WhatsAppStubAdapter,
)


def get_adapter_registry() -> dict[str, SocialPlatformAdapter]:
    """Build the platform adapter registry based on current environment config."""
    settings = get_settings()
    registry: dict[str, SocialPlatformAdapter] = {
        "facebook": MetaFacebookAdapter(),
        "instagram": MetaInstagramAdapter(),
        "whatsapp": WhatsAppStubAdapter(),
        "tiktok": TikTokStubAdapter(),
        "linkedin": LinkedInStubAdapter(),
    }
    if settings.app_env in ("development", "test") and settings.enable_mock_social_adapter:
        from app.integrations.dev.mock_adapter import MockAdapter
        registry["mock"] = MockAdapter()
    return registry


def get_adapter(platform: str) -> SocialPlatformAdapter:
    """Resolve an adapter by platform key."""
    key = platform.lower().strip()
    if key == "mock":
        try:
            settings = get_settings()
        except Exception as exc:
            raise NotImplementedForPlatformError("mock", "disabled in this environment") from exc
        if settings.is_production or not settings.enable_mock_social_adapter:
            raise NotImplementedForPlatformError("mock", "disabled in this environment")
    registry = get_adapter_registry()
    if key not in registry:
        if key == "mock":
            raise NotImplementedForPlatformError("mock", "disabled in this environment")
        raise NotFoundError("Platform adapter", platform)
    return registry[key]


def list_platform_catalog() -> list[dict]:
    """Return all platforms and their capabilities for UI rendering."""
    registry = get_adapter_registry()
    catalog = []
    for key, adapter in registry.items():
        caps = adapter.capabilities()
        catalog.append({
            "platform": key,
            "capabilities": caps.model_dump(),
            "coming_soon": caps.coming_soon,
            "is_mock": key == "mock",
        })
    return catalog
