"""Authentication service — registration, login, tokens, password management."""

import base64
import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode
from uuid import UUID, uuid4

import httpx
import structlog
from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import (
    AppException,
    AuthenticationError,
    ConflictError,
    InvalidTokenError,
    RateLimitedError,
    RefreshTokenReuseError,
    ValidationError,
)
from app.core.security import (
    LoginAttemptTracker,
    create_access_token,
    generate_refresh_token,
    generate_secure_token,
    hash_password,
    hash_token,
    password_needs_rehash,
    verify_password,
)
from app.core.state_store import kv_getdel_json, kv_set_json
from app.integrations.email.backend import get_email_backend
from app.models.user import RefreshToken, User
from app.services.audit import AuditService


def _utc_aware(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)

settings = get_settings()
logger = structlog.get_logger(__name__)


def _validate_password_policy(password: str) -> None:
    """Enforce minimum password policy (length + character variety)."""
    if len(password) < settings.password_min_length:
        raise ValidationError(
            f"Password must be at least {settings.password_min_length} characters long"
        )
    has_letter = any(c.isalpha() for c in password)
    has_digit = any(c.isdigit() for c in password)
    if not (has_letter and has_digit):
        raise ValidationError(
            "Password must contain at least one letter and one number"
        )


class AuthService:
    """Handles all authentication operations."""

    def __init__(self, db: AsyncSession):
        self.db = db
        self.audit = AuditService(db)
        self.login_tracker = LoginAttemptTracker()

    # ------------------------------------------------------------------
    # Registration
    # ------------------------------------------------------------------

    async def register(
        self,
        email: str,
        password: str,
        full_name: str,
        *,
        ip: str | None = None,
        user_agent: str | None = None,
    ) -> User:
        """Register a new user. Raises ConflictError if email is taken."""
        _validate_password_policy(password)

        normalized_email = email.lower().strip()
        result = await self.db.execute(
            select(User).where(User.email == normalized_email)
        )
        if result.scalar_one_or_none():
            raise ConflictError("An account with this email already exists")

        user = User(
            email=normalized_email,
            password_hash=hash_password(password),
            full_name=full_name.strip(),
        )
        self.db.add(user)
        await self.db.flush()

        await self._send_verification_email(user)
        await self.audit.log(
            "user.registered",
            actor_user_id=user.id,
            entity_type="user",
            entity_id=str(user.id),
            ip=ip,
            user_agent=user_agent,
        )

        await self.db.commit()
        await self.db.refresh(user)
        return user

    # ------------------------------------------------------------------
    # Login (with brute-force protection)
    # ------------------------------------------------------------------

    async def login(
        self,
        email: str,
        password: str,
        user_agent: str | None = None,
        ip: str | None = None,
    ) -> tuple[str, str, User]:
        """Authenticate a user. Returns (access_token, refresh_token, user)."""
        normalized_email = email.lower().strip()

        # Check brute-force lockout
        lock_ttl = await self.login_tracker.check_lockout(normalized_email)
        if lock_ttl is not None:
            raise RateLimitedError(retry_after=lock_ttl)

        result = await self.db.execute(
            select(User).where(User.email == normalized_email)
        )
        user = result.scalar_one_or_none()

        if user is None or not verify_password(password, user.password_hash):
            lockout = await self.login_tracker.record_failure(normalized_email)
            await self.audit.log(
                "user.login_failed",
                actor_user_id=user.id if user else None,
                actor_type="user" if user else "anonymous",
                metadata={"email": normalized_email, "locked_out": lockout is not None},
                ip=ip,
                user_agent=user_agent,
            )
            await self.db.commit()
            if lockout is not None:
                raise RateLimitedError(retry_after=lockout)
            raise AuthenticationError("Invalid email or password")

        if not user.is_active:
            raise AuthenticationError("Account is deactivated")

        await self.login_tracker.clear(normalized_email)

        if password_needs_rehash(user.password_hash):
            user.password_hash = hash_password(password)

        return await self._issue_session_tokens(
            user, event_name="user.login", user_agent=user_agent, ip=ip
        )

    # ------------------------------------------------------------------
    # Google OAuth 2.0 / OIDC
    # ------------------------------------------------------------------

    async def get_google_auth_url(self) -> tuple[str, str]:
        """Build a Google OAuth 2.0 authorization URL with state and PKCE."""
        cfg = get_settings()
        if not cfg.google_oauth_enabled:
            raise ValidationError(
                "Google Sign-In is not configured. Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET."
            )

        state = secrets.token_urlsafe(32)
        code_verifier = secrets.token_urlsafe(48)
        code_challenge = (
            base64.urlsafe_b64encode(hashlib.sha256(code_verifier.encode()).digest())
            .rstrip(b"=")
            .decode()
        )

        await kv_set_json(
            f"google_oauth:{state}",
            {
                "code_verifier": code_verifier,
                "redirect_uri": cfg.google_redirect_uri,
            },
            ttl_seconds=600,
        )

        params = urlencode(
            {
                "client_id": cfg.google_client_id,
                "redirect_uri": cfg.google_redirect_uri,
                "response_type": "code",
                "scope": "openid email profile",
                "state": state,
                "prompt": "select_account",
                "access_type": "online",
                "code_challenge": code_challenge,
                "code_challenge_method": "S256",
            }
        )
        return f"https://accounts.google.com/o/oauth2/v2/auth?{params}", state

    async def authenticate_google(
        self,
        code: str,
        state: str,
        *,
        user_agent: str | None = None,
        ip: str | None = None,
    ) -> tuple[str, str, User]:
        """Exchange a Google OAuth code for tokens, upsert the user, and issue a session."""
        cfg = get_settings()
        if not cfg.google_oauth_enabled:
            raise ValidationError(
                "Google Sign-In is not configured. Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET."
            )

        state_data = await kv_getdel_json(f"google_oauth:{state}")
        if not state_data:
            raise AuthenticationError(
                "Invalid or expired Google sign-in state. Please try again."
            )

        code_verifier = state_data.get("code_verifier", "")
        redirect_uri = state_data.get("redirect_uri") or cfg.google_redirect_uri

        async with httpx.AsyncClient(timeout=15.0) as client:
            token_resp = await client.post(
                "https://oauth2.googleapis.com/token",
                data={
                    "code": code,
                    "client_id": cfg.google_client_id,
                    "client_secret": cfg.google_client_secret,
                    "redirect_uri": redirect_uri,
                    "grant_type": "authorization_code",
                    "code_verifier": code_verifier,
                },
            )
            if token_resp.status_code != 200:
                await logger.awarning(
                    "google_token_exchange_failed",
                    status_code=token_resp.status_code,
                    body=token_resp.text[:300],
                )
                raise AppException(
                    status_code=502,
                    error_code="GOOGLE_OAUTH_ERROR",
                    message="Failed to verify authorization code with Google.",
                )
            token_payload = token_resp.json()
            google_access_token = token_payload.get("access_token")
            if not google_access_token:
                raise AppException(
                    status_code=502,
                    error_code="GOOGLE_OAUTH_ERROR",
                    message="Google did not return an access token.",
                )

            userinfo_resp = await client.get(
                "https://openidconnect.googleapis.com/v1/userinfo",
                headers={"Authorization": f"Bearer {google_access_token}"},
            )
            if userinfo_resp.status_code != 200:
                await logger.awarning(
                    "google_userinfo_failed",
                    status_code=userinfo_resp.status_code,
                )
                raise AppException(
                    status_code=502,
                    error_code="GOOGLE_OAUTH_ERROR",
                    message="Failed to fetch Google user profile.",
                )
            userinfo = userinfo_resp.json()

        google_sub = userinfo.get("sub")
        raw_email = userinfo.get("email")
        email_verified = userinfo.get("email_verified")
        full_name = (userinfo.get("name") or "").strip()
        picture = userinfo.get("picture")

        if not google_sub or not raw_email:
            raise AuthenticationError("Google account did not provide an email address.")
        if email_verified is not True:
            raise AuthenticationError(
                "Your Google email address must be verified to sign in."
            )

        normalized_email = raw_email.lower().strip()
        result = await self.db.execute(
            select(User).where(
                or_(User.google_sub == google_sub, User.email == normalized_email)
            )
        )
        user = result.scalar_one_or_none()
        now = datetime.now(timezone.utc)
        event_name = "user.login_google"

        if user is None:
            user = User(
                email=normalized_email,
                password_hash=None,
                google_sub=google_sub,
                full_name=full_name or normalized_email.split("@")[0],
                avatar_url=picture,
                email_verified_at=now,
            )
            self.db.add(user)
            await self.db.flush()
            event_name = "user.registered_google"
        else:
            if not user.is_active:
                raise AuthenticationError("Account is deactivated")
            if not user.google_sub:
                user.google_sub = google_sub
            if user.email_verified_at is None:
                user.email_verified_at = now
            if not user.avatar_url and picture:
                user.avatar_url = picture
            if not user.full_name and full_name:
                user.full_name = full_name

        return await self._issue_session_tokens(
            user, event_name=event_name, user_agent=user_agent, ip=ip
        )

    async def _issue_session_tokens(
        self,
        user: User,
        *,
        event_name: str,
        user_agent: str | None = None,
        ip: str | None = None,
    ) -> tuple[str, str, User]:
        user.last_login_at = datetime.now(timezone.utc)

        access_token = create_access_token(
            str(user.id), is_platform_admin=user.is_platform_admin
        )
        refresh_token = await self._create_refresh_token(
            user.id, user_agent=user_agent, ip=ip
        )

        await self.audit.log(
            event_name,
            actor_user_id=user.id,
            entity_type="user",
            entity_id=str(user.id),
            ip=ip,
            user_agent=user_agent,
        )

        await self.db.commit()
        return access_token, refresh_token, user

    # ------------------------------------------------------------------
    # Token Refresh (with rotation and reuse detection)
    # ------------------------------------------------------------------

    async def refresh_tokens(
        self,
        raw_refresh_token: str,
        user_agent: str | None = None,
        ip: str | None = None,
    ) -> tuple[str, str]:
        """Rotate a refresh token. Revokes whole family on reuse."""
        token_hash_value = hash_token(raw_refresh_token)

        result = await self.db.execute(
            select(RefreshToken).where(
                RefreshToken.token_hash == token_hash_value,
                RefreshToken.user_agent.notin_(["password_reset", "email_verification"])
                | RefreshToken.user_agent.is_(None),
            )
        )
        stored_token = result.scalar_one_or_none()

        if stored_token is None:
            raise InvalidTokenError("Invalid refresh token")

        if stored_token.revoked_at is not None:
            await self._revoke_family(stored_token.family_id)
            await self.audit.log(
                "user.refresh_token_reuse_detected",
                actor_user_id=stored_token.user_id,
                metadata={"family_id": str(stored_token.family_id)},
                ip=ip,
                user_agent=user_agent,
            )
            await self.db.commit()
            await logger.awarning(
                "refresh_token_reuse_detected",
                family_id=str(stored_token.family_id),
                user_id=str(stored_token.user_id),
                ip=ip,
            )
            raise RefreshTokenReuseError()

        if _utc_aware(stored_token.expires_at) < datetime.now(timezone.utc):
            raise InvalidTokenError(
                "Refresh token has expired", error_code="AUTH_TOKEN_EXPIRED"
            )

        result = await self.db.execute(
            select(User).where(User.id == stored_token.user_id)
        )
        user = result.scalar_one_or_none()
        if user is None or not user.is_active:
            raise InvalidTokenError("User not found or inactive")

        new_raw_token = generate_refresh_token()
        new_token_hash = hash_token(new_raw_token)

        new_token = RefreshToken(
            user_id=user.id,
            token_hash=new_token_hash,
            family_id=stored_token.family_id,
            expires_at=datetime.now(timezone.utc)
            + timedelta(days=settings.refresh_token_expire_days),
            user_agent=user_agent,
            ip=ip,
        )
        self.db.add(new_token)
        await self.db.flush()

        stored_token.revoked_at = datetime.now(timezone.utc)
        stored_token.replaced_by = new_token.id

        access_token = create_access_token(
            str(user.id), is_platform_admin=user.is_platform_admin
        )

        await self.db.commit()
        return access_token, new_raw_token

    # ------------------------------------------------------------------
    # Logout
    # ------------------------------------------------------------------

    async def logout(self, raw_refresh_token: str) -> None:
        """Revoke a single refresh token."""
        token_hash_value = hash_token(raw_refresh_token)
        result = await self.db.execute(
            select(RefreshToken).where(
                RefreshToken.token_hash == token_hash_value,
                RefreshToken.revoked_at.is_(None),
            )
        )
        stored_token = result.scalar_one_or_none()
        if stored_token:
            stored_token.revoked_at = datetime.now(timezone.utc)
            await self.db.commit()

    async def logout_all(
        self, user_id: UUID, *, ip: str | None = None, commit: bool = True
    ) -> None:
        """Revoke all refresh tokens for a user."""
        await self.db.execute(
            update(RefreshToken)
            .where(
                RefreshToken.user_id == user_id,
                RefreshToken.revoked_at.is_(None),
            )
            .values(revoked_at=datetime.now(timezone.utc))
        )
        if commit:
            await self.audit.log(
                "user.logout_all",
                actor_user_id=user_id,
                entity_type="user",
                entity_id=str(user_id),
                ip=ip,
            )
            await self.db.commit()

    # ------------------------------------------------------------------
    # Password Management
    # ------------------------------------------------------------------

    async def change_password(
        self,
        user_id: UUID,
        current_password: str,
        new_password: str,
        *,
        ip: str | None = None,
    ) -> None:
        """Change user password. Revokes all refresh tokens."""
        _validate_password_policy(new_password)

        result = await self.db.execute(select(User).where(User.id == user_id))
        user = result.scalar_one_or_none()
        if user is None:
            raise InvalidTokenError("User not found")

        if not verify_password(current_password, user.password_hash):
            raise AuthenticationError("Current password is incorrect")

        user.password_hash = hash_password(new_password)
        await self.logout_all(user_id, commit=False)
        await self.audit.log(
            "user.password_changed",
            actor_user_id=user_id,
            entity_type="user",
            entity_id=str(user_id),
            ip=ip,
        )
        await self.db.commit()

    async def forgot_password(self, email: str) -> None:
        """Send a password reset email without leaking account existence."""
        result = await self.db.execute(
            select(User).where(User.email == email.lower().strip())
        )
        user = result.scalar_one_or_none()
        if user is None:
            return

        token = generate_secure_token()
        reset_token = RefreshToken(
            user_id=user.id,
            token_hash=hash_token(f"reset:{token}"),
            family_id=uuid4(),
            expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
            user_agent="password_reset",
        )
        self.db.add(reset_token)
        await self.db.commit()

        email_backend = get_email_backend()
        reset_url = f"{settings.frontend_url}/reset-password?token={token}"
        await email_backend.send(
            to=user.email,
            subject="Reset your SocialPilot AI password",
            body_text=(
                f"Hello {user.full_name},\n\n"
                f"You requested a password reset. Click the link below:\n\n"
                f"{reset_url}\n\n"
                f"This link expires in 1 hour.\n\n"
                f"If you didn't request this, ignore this email.\n\n"
                f"— SocialPilot AI"
            ),
        )

    async def reset_password(
        self, token: str, new_password: str, *, ip: str | None = None
    ) -> None:
        """Reset password using a reset token."""
        _validate_password_policy(new_password)

        token_hash_value = hash_token(f"reset:{token}")
        result = await self.db.execute(
            select(RefreshToken).where(
                RefreshToken.token_hash == token_hash_value,
                RefreshToken.revoked_at.is_(None),
                RefreshToken.user_agent == "password_reset",
            )
        )
        stored_token = result.scalar_one_or_none()

        if stored_token is None:
            raise InvalidTokenError("Invalid or expired reset token")

        if _utc_aware(stored_token.expires_at) < datetime.now(timezone.utc):
            raise InvalidTokenError(
                "Reset token has expired", error_code="AUTH_TOKEN_EXPIRED"
            )

        result = await self.db.execute(
            select(User).where(User.id == stored_token.user_id)
        )
        user = result.scalar_one_or_none()
        if user is None:
            raise InvalidTokenError("User not found")

        user.password_hash = hash_password(new_password)
        stored_token.revoked_at = datetime.now(timezone.utc)
        await self.logout_all(user.id, commit=False)
        await self.audit.log(
            "user.password_reset",
            actor_user_id=user.id,
            entity_type="user",
            entity_id=str(user.id),
            ip=ip,
        )
        await self.db.commit()

    # ------------------------------------------------------------------
    # Email Verification
    # ------------------------------------------------------------------

    async def verify_email(self, token: str) -> None:
        """Verify a user's email address."""
        token_hash_value = hash_token(f"verify:{token}")
        result = await self.db.execute(
            select(RefreshToken).where(
                RefreshToken.token_hash == token_hash_value,
                RefreshToken.revoked_at.is_(None),
                RefreshToken.user_agent == "email_verification",
            )
        )
        stored_token = result.scalar_one_or_none()

        if stored_token is None:
            raise InvalidTokenError("Invalid or expired verification token")

        if _utc_aware(stored_token.expires_at) < datetime.now(timezone.utc):
            raise InvalidTokenError(
                "Verification token has expired", error_code="AUTH_TOKEN_EXPIRED"
            )

        result = await self.db.execute(
            select(User).where(User.id == stored_token.user_id)
        )
        user = result.scalar_one_or_none()
        if user is None:
            raise InvalidTokenError("User not found")

        user.email_verified_at = datetime.now(timezone.utc)
        stored_token.revoked_at = datetime.now(timezone.utc)
        await self.audit.log(
            "user.email_verified",
            actor_user_id=user.id,
            entity_type="user",
            entity_id=str(user.id),
        )
        await self.db.commit()

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    async def _create_refresh_token(
        self,
        user_id: UUID,
        user_agent: str | None = None,
        ip: str | None = None,
        family_id: UUID | None = None,
    ) -> str:
        raw_token = generate_refresh_token()
        token = RefreshToken(
            user_id=user_id,
            token_hash=hash_token(raw_token),
            family_id=family_id or uuid4(),
            expires_at=datetime.now(timezone.utc)
            + timedelta(days=settings.refresh_token_expire_days),
            user_agent=user_agent,
            ip=ip,
        )
        self.db.add(token)
        await self.db.flush()
        return raw_token

    async def _revoke_family(self, family_id: UUID) -> None:
        await self.db.execute(
            update(RefreshToken)
            .where(
                RefreshToken.family_id == family_id,
                RefreshToken.revoked_at.is_(None),
            )
            .values(revoked_at=datetime.now(timezone.utc))
        )

    async def _send_verification_email(self, user: User) -> None:
        token = generate_secure_token()
        verification_token = RefreshToken(
            user_id=user.id,
            token_hash=hash_token(f"verify:{token}"),
            family_id=uuid4(),
            expires_at=datetime.now(timezone.utc) + timedelta(hours=24),
            user_agent="email_verification",
        )
        self.db.add(verification_token)

        email_backend = get_email_backend()
        verify_url = f"{settings.frontend_url}/verify-email?token={token}"
        await email_backend.send(
            to=user.email,
            subject="Verify your SocialPilot AI email",
            body_text=(
                f"Hello {user.full_name},\n\n"
                f"Welcome to SocialPilot AI! Please verify your email:\n\n"
                f"{verify_url}\n\n"
                f"This link expires in 24 hours.\n\n"
                f"— SocialPilot AI"
            ),
        )
