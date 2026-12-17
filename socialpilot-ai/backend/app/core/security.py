"""Security utilities — password hashing, JWT, CSRF, brute-force lockout, token encryption."""

import hashlib
import hmac
import secrets
import time
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import (
    HashingError,
    InvalidHashError,
    VerificationError,
    VerifyMismatchError,
)
from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings

settings = get_settings()

# --- Password Hashing (Argon2id) ---

_ph = PasswordHasher(
    time_cost=3,
    memory_cost=65536,  # 64 MiB
    parallelism=4,
    hash_len=32,
    salt_len=16,
)


def hash_password(password: str) -> str:
    """Hash a password with Argon2id."""
    return _ph.hash(password)


def verify_password(plain_password: str, hashed_password: str | None) -> bool:
    """Verify a password against its Argon2id hash."""
    if not hashed_password:
        return False
    try:
        return _ph.verify(hashed_password, plain_password)
    except (VerifyMismatchError, VerificationError, InvalidHashError, HashingError):
        return False


def password_needs_rehash(hashed_password: str) -> bool:
    """Check if a password hash should be rehashed with updated parameters."""
    return _ph.check_needs_rehash(hashed_password)


# --- JWT Tokens ---


def create_access_token(
    user_id: str,
    is_platform_admin: bool = False,
    extra_claims: dict[str, Any] | None = None,
) -> str:
    """Create a short-lived JWT access token."""
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_id,
        "iat": now,
        "exp": now + timedelta(minutes=settings.access_token_expire_minutes),
        "jti": str(uuid4()),
        "type": "access",
        "is_platform_admin": is_platform_admin,
    }
    if extra_claims:
        payload.update(extra_claims)
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict[str, Any]:
    """Decode and validate a JWT access token. Raises jwt.PyJWTError on failure."""
    payload = jwt.decode(
        token,
        settings.jwt_secret_key,
        algorithms=[settings.jwt_algorithm],
    )
    if payload.get("type") != "access":
        raise jwt.InvalidTokenError("Not an access token")
    return payload


# --- Refresh & CSRF Tokens ---


def generate_refresh_token() -> str:
    """Generate a cryptographically secure opaque refresh token."""
    return secrets.token_urlsafe(64)


def generate_csrf_token() -> str:
    """Generate a cryptographically secure CSRF token for double-submit cookie."""
    return secrets.token_urlsafe(32)


def verify_csrf_token(cookie_token: str | None, header_token: str | None) -> bool:
    """Constant-time comparison of CSRF cookie and header tokens."""
    if not cookie_token or not header_token:
        return False
    return hmac.compare_digest(cookie_token, header_token)


def hash_token(token: str) -> str:
    """Hash an opaque token for storage (SHA-256)."""
    return hashlib.sha256(token.encode()).hexdigest()


# --- Password Reset / Email Verification Tokens ---


def generate_secure_token() -> str:
    """Generate a secure random token for password resets, email verification, etc."""
    return secrets.token_urlsafe(48)


# --- Login Brute-Force Protection ---

MAX_FAILED_LOGINS = 5
LOCKOUT_WINDOW_SECONDS = 900  # 15 minutes
LOCKOUT_DURATION_SECONDS = 300  # 5 minutes

# Fallback in-memory tracker used only when Redis is unavailable (e.g., unit tests)
_memory_login_failures: dict[str, list[float]] = {}
_memory_lockouts: dict[str, float] = {}


class LoginAttemptTracker:
    """Tracks failed login attempts per account/IP with Redis + in-memory fallback."""

    def __init__(self, redis_url: str | None = None):
        self.redis_url = redis_url or settings.redis_url

    async def check_lockout(self, identifier: str) -> int | None:
        """Return remaining lockout seconds if locked out, else None."""
        key = f"login_lockout:{identifier.lower()}"
        try:
            import redis.asyncio as aioredis
            r = aioredis.from_url(self.redis_url, socket_connect_timeout=1)
            ttl = await r.ttl(key)
            await r.aclose()
            if ttl and ttl > 0:
                return int(ttl)
            return None
        except Exception:
            now = time.time()
            until = _memory_lockouts.get(key)
            if until and until > now:
                return int(until - now) + 1
            _memory_lockouts.pop(key, None)
            return None

    async def record_failure(self, identifier: str) -> int | None:
        """Record a failed login attempt. Returns lockout seconds if threshold reached."""
        norm = identifier.lower()
        fail_key = f"login_failures:{norm}"
        lock_key = f"login_lockout:{norm}"
        try:
            import redis.asyncio as aioredis
            r = aioredis.from_url(self.redis_url, socket_connect_timeout=1)
            count = await r.incr(fail_key)
            if count == 1:
                await r.expire(fail_key, LOCKOUT_WINDOW_SECONDS)
            if count >= MAX_FAILED_LOGINS:
                await r.setex(lock_key, LOCKOUT_DURATION_SECONDS, "1")
                await r.delete(fail_key)
                await r.aclose()
                return LOCKOUT_DURATION_SECONDS
            await r.aclose()
            return None
        except Exception:
            now = time.time()
            attempts = [t for t in _memory_login_failures.get(fail_key, []) if now - t < LOCKOUT_WINDOW_SECONDS]
            attempts.append(now)
            if len(attempts) >= MAX_FAILED_LOGINS:
                _memory_lockouts[lock_key] = now + LOCKOUT_DURATION_SECONDS
                _memory_login_failures.pop(fail_key, None)
                return LOCKOUT_DURATION_SECONDS
            _memory_login_failures[fail_key] = attempts
            return None

    async def clear(self, identifier: str) -> None:
        """Clear failed login counters on successful authentication."""
        norm = identifier.lower()
        fail_key = f"login_failures:{norm}"
        lock_key = f"login_lockout:{norm}"
        try:
            import redis.asyncio as aioredis
            r = aioredis.from_url(self.redis_url, socket_connect_timeout=1)
            await r.delete(fail_key, lock_key)
            await r.aclose()
        except Exception:
            _memory_login_failures.pop(fail_key, None)
            _memory_lockouts.pop(lock_key, None)


# --- Social Token Encryption (Fernet with key_id + key rotation) ---


def _build_keyring() -> dict[str, Fernet]:
    """Build mapping of key_id -> Fernet from active and previous rotation keys."""
    current_settings = get_settings()
    keyring: dict[str, Fernet] = {}

    active_key = current_settings.token_encryption_key
    if active_key and active_key != "change-me-generate-a-fernet-key":
        keyring[current_settings.token_encryption_key_id] = Fernet(active_key.encode())

    prev_raw = current_settings.token_encryption_previous_keys
    if prev_raw:
        for pair in prev_raw.split(","):
            pair = pair.strip()
            if ":" not in pair:
                continue
            kid, ksecret = pair.split(":", 1)
            kid = kid.strip()
            ksecret = ksecret.strip()
            if kid and ksecret:
                keyring[kid] = Fernet(ksecret.encode())

    return keyring


def encrypt_token(plaintext: str) -> str:
    """Encrypt a social platform token using the active key. Returns 'key_id:ciphertext'."""
    current_settings = get_settings()
    keyring = _build_keyring()
    active_fernet = keyring.get(current_settings.token_encryption_key_id)
    if active_fernet is None:
        raise ValueError("Token encryption key not configured")
    ciphertext = active_fernet.encrypt(plaintext.encode()).decode()
    return f"{current_settings.token_encryption_key_id}:{ciphertext}"


def decrypt_token(encrypted: str) -> str:
    """Decrypt a social platform token using its stored key_id (supports rotated keys)."""
    keyring = _build_keyring()
    if not keyring:
        raise ValueError("Token encryption key not configured")
    parts = encrypted.split(":", 1)
    if len(parts) != 2:
        raise ValueError("Invalid encrypted token format")
    key_id, ciphertext = parts
    fernet = keyring.get(key_id)
    if fernet is None:
        raise ValueError(f"Unknown encryption key ID '{key_id}'")
    try:
        return fernet.decrypt(ciphertext.encode()).decode()
    except InvalidToken as e:
        raise ValueError("Failed to decrypt token — wrong key or corrupted data") from e


def rotate_encrypted_token(encrypted: str) -> tuple[str, bool]:
    """Re-encrypt token under the current active key_id if encrypted with an older key."""
    current_settings = get_settings()
    parts = encrypted.split(":", 1)
    if len(parts) == 2 and parts[0] == current_settings.token_encryption_key_id:
        return encrypted, False
    plaintext = decrypt_token(encrypted)
    return encrypt_token(plaintext), True
