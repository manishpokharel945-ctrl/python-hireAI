"""Social integration service — Meta OAuth, MockAdapter connection, health checks, disconnect."""

import secrets
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID

import structlog
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.dependencies import TenantContext, set_rls_context
from app.core.exceptions import (
    ExternalIntegrationError,
    NotFoundError,
    NotImplementedForPlatformError,
    SocialAccountConflictError,
    ValidationError,
)
from app.core.security import decrypt_token, encrypt_token
from app.core.state_store import kv_getdel_json, kv_set_json
from app.integrations.social.meta import META_COMBINED_SCOPES, MetaFacebookAdapter
from app.integrations.social.registry import get_adapter, list_platform_catalog
from app.models.domain import SocialAccount
from app.repositories import SocialAccountRepository
from app.services.audit import AuditService
from app.services.entitlement import EntitlementService

logger = structlog.get_logger(__name__)

OAUTH_STATE_TTL = 600  # 10 minutes
SELECTION_TOKEN_TTL = 600  # 10 minutes


async def _find_active_account_globally(
    db: AsyncSession, platform: str, platform_account_id: str
) -> SocialAccount | None:
    """Check if (platform, platform_account_id) is connected anywhere across tenants."""
    dialect = db.bind.dialect.name if db.bind else "postgresql"
    if dialect == "postgresql":
        await db.execute(text("SELECT set_config('app.bypass_rls', 'on', true)"))
    try:
        res = await db.execute(
            select(SocialAccount).where(
                SocialAccount.platform == platform,
                SocialAccount.platform_account_id == platform_account_id,
                SocialAccount.status != "disconnected",
            )
        )
        return res.scalar_one_or_none()
    finally:
        if dialect == "postgresql":
            await db.execute(text("SELECT set_config('app.bypass_rls', 'off', true)"))


def serialize_social_account(account: SocialAccount) -> dict[str, Any]:
    """Convert a SocialAccount ORM row to a safe public dict (never exposes tokens)."""
    adapter = get_adapter(account.platform)
    granted = [s for s in (account.scopes_granted or "").split(",") if s]
    required = list(adapter.required_scopes)
    missing = sorted(set(required) - set(granted)) if granted else []
    meta = account.metadata_ or {}
    return {
        "id": account.id,
        "business_id": account.business_id,
        "platform": account.platform,
        "platform_account_id": account.platform_account_id,
        "display_name": account.display_name,
        "username": account.username,
        "profile_picture_url": account.profile_picture_url,
        "token_expires_at": account.token_expires_at,
        "scopes_granted": granted,
        "missing_scopes": missing,
        "status": account.status,
        "last_error": account.last_error,
        "last_synced_at": account.last_synced_at,
        "capabilities": account.capabilities or adapter.capabilities().model_dump(),
        "is_mock": bool(meta.get("is_mock", False)),
        "created_at": account.created_at,
        "updated_at": account.updated_at,
    }


class SocialService:
    """Orchestrates social account OAuth, selection, checks, and disconnection."""

    def __init__(self, db: AsyncSession, ctx: TenantContext):
        self.db = db
        self.ctx = ctx
        self.repo = SocialAccountRepository(db, ctx)
        self.audit = AuditService(db)

    async def list_accounts(self) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        accounts = await self.repo.list_connected()
        items = [serialize_social_account(a) for a in accounts]
        return items, list_platform_catalog()

    async def initiate_meta_connect(
        self, platform: str = "facebook", scopes: list[str] | None = None
    ) -> dict[str, str]:
        """Generate single-use OAuth state and return Meta authorization URL."""
        settings = get_settings()
        entitlement = EntitlementService(self.db)
        await entitlement.check_max_social_accounts(self.ctx.business_id, additional=1)

        adapter = get_adapter(platform)
        state = secrets.token_urlsafe(32)
        nonce = secrets.token_urlsafe(16)

        await kv_set_json(
            f"oauth_state:{state}",
            {
                "user_id": str(self.ctx.user_id),
                "business_id": str(self.ctx.business_id),
                "platform": platform,
                "nonce": nonce,
            },
            OAUTH_STATE_TTL,
        )

        auth_url = await adapter.get_authorization_url(
            state=state,
            redirect_uri=settings.meta_redirect_uri,
            scopes=scopes or META_COMBINED_SCOPES,
        )
        return {"authorization_url": auth_url, "state": state}

    async def handle_meta_callback(
        self,
        *,
        code: str | None = None,
        state: str | None = None,
        error: str | None = None,
        error_description: str | None = None,
    ) -> dict[str, Any]:
        """Validate OAuth state, exchange code, and return connectable Pages/IG accounts."""
        if error:
            if error == "access_denied":
                raise ExternalIntegrationError(
                    "Connection cancelled: you declined permissions on Meta.",
                    status_code=400,
                    error_code="OAUTH_ACCESS_DENIED",
                )
            raise ExternalIntegrationError(
                f"Meta OAuth failed: {error_description or error}",
                status_code=400,
                error_code="OAUTH_ERROR",
            )

        if not state or not code:
            raise ValidationError("Missing required OAuth 'code' or 'state' parameter")

        state_data = await kv_getdel_json(f"oauth_state:{state}")
        if state_data is None:
            raise ValidationError("Invalid, expired, or already used OAuth state")

        if (
            state_data.get("user_id") != str(self.ctx.user_id)
            or state_data.get("business_id") != str(self.ctx.business_id)
        ):
            raise ValidationError("OAuth state does not match your active session or workspace")

        settings = get_settings()
        meta_adapter = MetaFacebookAdapter()
        token_result = await meta_adapter.exchange_code_for_token(
            code, settings.meta_redirect_uri
        )
        discovered = await meta_adapter.list_connectable_accounts(
            token_result.access_token
        )

        if not discovered:
            raise ExternalIntegrationError(
                "No Facebook Pages found on this account. You must manage at least one Facebook Page (or if the Meta App is in Development mode, ensure your account is added as a Tester).",
                status_code=422,
                error_code="NO_PAGES_FOUND",
            )

        granted = token_result.scopes
        missing = sorted(set(META_COMBINED_SCOPES) - set(granted)) if granted else []

        # Store raw page tokens server-side behind an opaque selection_token
        selection_token = secrets.token_urlsafe(32)
        server_accounts: list[dict[str, Any]] = []
        public_accounts: list[dict[str, Any]] = []

        for page in discovered:
            conflict_fb = await _find_active_account_globally(
                self.db, "facebook", page.platform_account_id
            )
            fb_elsewhere = bool(
                conflict_fb and conflict_fb.business_id != self.ctx.business_id
            )

            ig_dict = None
            if page.linked_instagram:
                conflict_ig = await _find_active_account_globally(
                    self.db, "instagram", page.linked_instagram.platform_account_id
                )
                ig_elsewhere = bool(
                    conflict_ig and conflict_ig.business_id != self.ctx.business_id
                )
                ig_dict = {
                    **page.linked_instagram.model_dump(),
                    "already_connected_elsewhere": ig_elsewhere,
                }

            # Re-bind tenant RLS after global lookup
            await set_rls_context(
                self.db, business_id=self.ctx.business_id, user_id=self.ctx.user_id
            )

            server_accounts.append({
                "platform": "facebook",
                "platform_account_id": page.platform_account_id,
                "display_name": page.display_name,
                "username": page.username,
                "profile_picture_url": page.profile_picture_url,
                "access_token_encrypted": encrypt_token(page.access_token),
                "linked_instagram": ig_dict,
            })
            public_accounts.append({
                "platform": "facebook",
                "platform_account_id": page.platform_account_id,
                "display_name": page.display_name,
                "username": page.username,
                "profile_picture_url": page.profile_picture_url,
                "linked_instagram": ig_dict,
                "warning": page.warning,
                "already_connected_elsewhere": fb_elsewhere,
            })

        expires_at = (
            (datetime.now(timezone.utc) + timedelta(seconds=token_result.expires_in)).isoformat()
            if token_result.expires_in
            else None
        )
        await kv_set_json(
            f"oauth_select:{selection_token}",
            {
                "user_id": str(self.ctx.user_id),
                "business_id": str(self.ctx.business_id),
                "granted_scopes": granted,
                "expires_at": expires_at,
                "accounts": server_accounts,
            },
            SELECTION_TOKEN_TTL,
        )

        return {
            "selection_token": selection_token,
            "granted_scopes": granted,
            "missing_scopes": missing,
            "accounts": public_accounts,
        }

    async def select_meta_accounts(
        self, selection_token: str, choices: list[dict[str, str]]
    ) -> list[dict[str, Any]]:
        """Persist user-selected Facebook Pages & Instagram Professional accounts."""
        data = await kv_getdel_json(f"oauth_select:{selection_token}")
        if data is None:
            raise ValidationError("Selection session expired. Please reconnect.")
        if (
            data.get("user_id") != str(self.ctx.user_id)
            or data.get("business_id") != str(self.ctx.business_id)
        ):
            raise ValidationError("Selection token does not match current workspace")

        entitlement = EntitlementService(self.db)
        await entitlement.check_max_social_accounts(
            self.ctx.business_id, additional=len(choices)
        )

        # Build lookup of discovered pages & linked IG accounts
        by_key: dict[tuple[str, str], dict[str, Any]] = {}
        for page in data["accounts"]:
            by_key[("facebook", page["platform_account_id"])] = {
                "platform": "facebook",
                "platform_account_id": page["platform_account_id"],
                "display_name": page["display_name"],
                "username": page.get("username"),
                "profile_picture_url": page.get("profile_picture_url"),
                "access_token_encrypted": page["access_token_encrypted"],
                "page_id_for_webhook": page["platform_account_id"],
            }
            if page.get("linked_instagram"):
                ig = page["linked_instagram"]
                by_key[("instagram", ig["platform_account_id"])] = {
                    "platform": "instagram",
                    "platform_account_id": ig["platform_account_id"],
                    "display_name": ig["display_name"],
                    "username": ig.get("username"),
                    "profile_picture_url": ig.get("profile_picture_url"),
                    # IG Messaging uses the linked Page access token
                    "access_token_encrypted": page["access_token_encrypted"],
                    "page_id_for_webhook": page["platform_account_id"],
                }

        granted_str = ",".join(data.get("granted_scopes", []))
        expires_at = (
            datetime.fromisoformat(data["expires_at"])
            if data.get("expires_at")
            else None
        )
        meta_adapter = MetaFacebookAdapter()
        connected: list[SocialAccount] = []

        for choice in choices:
            key = (choice["platform"], choice["platform_account_id"])
            item = by_key.get(key)
            if not item:
                raise ValidationError(
                    f"Account {choice['platform']}:{choice['platform_account_id']} not in OAuth selection"
                )

            existing_global = await _find_active_account_globally(
                self.db, item["platform"], item["platform_account_id"]
            )
            await set_rls_context(
                self.db, business_id=self.ctx.business_id, user_id=self.ctx.user_id
            )
            if existing_global and existing_global.business_id != self.ctx.business_id:
                raise SocialAccountConflictError(item["platform"])

            adapter = get_adapter(item["platform"])
            caps = adapter.capabilities().model_dump()

            existing_local = await self.repo.get_by_platform_account(
                item["platform"], item["platform_account_id"]
            )
            if existing_local:
                existing_local.display_name = item["display_name"]
                existing_local.username = item["username"]
                existing_local.profile_picture_url = item["profile_picture_url"]
                existing_local.access_token_encrypted = item["access_token_encrypted"]
                existing_local.token_expires_at = expires_at
                existing_local.scopes_granted = granted_str
                existing_local.status = "connected"
                existing_local.last_error = None
                existing_local.last_synced_at = datetime.now(timezone.utc)
                existing_local.capabilities = caps
                account = existing_local
            else:
                account = await self.repo.create(
                    platform=item["platform"],
                    platform_account_id=item["platform_account_id"],
                    display_name=item["display_name"],
                    username=item["username"],
                    profile_picture_url=item["profile_picture_url"],
                    access_token_encrypted=item["access_token_encrypted"],
                    token_expires_at=expires_at,
                    scopes_granted=granted_str,
                    status="connected",
                    last_synced_at=datetime.now(timezone.utc),
                    capabilities=caps,
                    metadata_={"linked_page_id": item["page_id_for_webhook"], "is_mock": False},
                )

            # Subscribe Page webhooks
            try:
                page_token = decrypt_token(item["access_token_encrypted"])
                await meta_adapter.subscribe_page_webhooks(
                    item["page_id_for_webhook"], page_token
                )
            except Exception as exc:
                account.last_error = f"Connected, but webhook subscription failed: {exc}"

            await self.audit.log(
                "social_account.connected",
                actor_user_id=self.ctx.user_id,
                business_id=self.ctx.business_id,
                entity_type="social_account",
                entity_id=str(account.id),
                metadata={"platform": account.platform, "platform_account_id": account.platform_account_id},
            )
            connected.append(account)

        try:
            await self.db.commit()
        except IntegrityError as exc:
            await self.db.rollback()
            raise SocialAccountConflictError("social") from exc

        for acc in connected:
            await self.db.refresh(acc)
        return [serialize_social_account(a) for a in connected]

    async def connect_mock_account(
        self, display_name: str, username: str
    ) -> dict[str, Any]:
        """Connect a development MockAdapter account (strictly dev/test only)."""
        settings = get_settings()
        if settings.is_production or not settings.enable_mock_social_adapter:
            raise NotImplementedForPlatformError("mock", "disabled in production")

        entitlement = EntitlementService(self.db)
        await entitlement.check_max_social_accounts(self.ctx.business_id, additional=1)

        adapter = get_adapter("mock")
        token_res = await adapter.exchange_code_for_token("mock", "http://localhost")
        platform_account_id = f"mock_{secrets.token_hex(6)}"

        account = await self.repo.create(
            platform="mock",
            platform_account_id=platform_account_id,
            display_name=f"[MOCK] {display_name}",
            username=username,
            access_token_encrypted=encrypt_token(token_res.access_token),
            token_expires_at=datetime.now(timezone.utc) + timedelta(days=60),
            scopes_granted=",".join(adapter.required_scopes),
            status="connected",
            last_synced_at=datetime.now(timezone.utc),
            capabilities=adapter.capabilities().model_dump(),
            metadata_={"is_mock": True},
        )
        await self.audit.log(
            "social_account.mock_connected",
            actor_user_id=self.ctx.user_id,
            business_id=self.ctx.business_id,
            entity_type="social_account",
            entity_id=str(account.id),
        )
        await self.db.commit()
        await self.db.refresh(account)
        return serialize_social_account(account)

    async def check_account(self, account_id: UUID) -> dict[str, Any]:
        """Run a live connection health check against the platform."""
        account = await self.repo.get_by_id(account_id)
        if not account:
            raise NotFoundError("SocialAccount", str(account_id))

        adapter = get_adapter(account.platform)
        health = await adapter.check_connection_status(account)
        account.status = health.status
        account.last_error = health.error
        account.last_synced_at = datetime.now(timezone.utc)
        if health.granted_scopes:
            account.scopes_granted = ",".join(health.granted_scopes)

        await self.db.commit()
        await self.db.refresh(account)
        return serialize_social_account(account)

    async def disconnect_account(self, account_id: UUID) -> None:
        """Disconnect social account: wipe tokens, keep conversations, audit log."""
        account = await self.repo.get_by_id(account_id)
        if not account:
            raise NotFoundError("SocialAccount", str(account_id))

        adapter = get_adapter(account.platform)
        await adapter.disconnect(account)

        account.status = "disconnected"
        account.access_token_encrypted = None
        account.refresh_token_encrypted = None
        account.last_error = None

        await self.audit.log(
            "social_account.disconnected",
            actor_user_id=self.ctx.user_id,
            business_id=self.ctx.business_id,
            entity_type="social_account",
            entity_id=str(account.id),
            metadata={"platform": account.platform},
        )
        await self.db.commit()
