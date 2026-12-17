"""Auth API router — registration, login, token refresh, CSRF, password management."""

from fastapi import APIRouter, Cookie, Depends, Header, Request, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.core.dependencies import CurrentUser, get_current_user
from app.core.exceptions import AuthenticationError, PermissionDeniedError
from app.core.rate_limit import limiter
from app.core.security import generate_csrf_token, verify_csrf_token
from app.models.user import User
from app.schemas.auth import (
    ChangePasswordRequest,
    ForgotPasswordRequest,
    GoogleAuthConfigResponse,
    GoogleAuthUrlResponse,
    GoogleCallbackRequest,
    LoginRequest,
    MessageResponse,
    RegisterRequest,
    ResetPasswordRequest,
    TokenResponse,
    UserResponse,
    VerifyEmailRequest,
)
from app.services.auth import AuthService

settings = get_settings()
router = APIRouter()


def _set_auth_cookies(response: Response, refresh_token: str) -> None:
    """Set HttpOnly refresh_token cookie and readable csrf_token cookie."""
    response.set_cookie(
        key="refresh_token",
        value=refresh_token,
        httponly=True,
        secure=not settings.is_development,
        samesite="lax",
        max_age=settings.refresh_token_expire_days * 86400,
        path="/api/v1/auth",
    )
    response.set_cookie(
        key="csrf_token",
        value=generate_csrf_token(),
        httponly=False,
        secure=not settings.is_development,
        samesite="lax",
        max_age=settings.refresh_token_expire_days * 86400,
        path="/",
    )


def _clear_auth_cookies(response: Response) -> None:
    """Clear the refresh and CSRF cookies."""
    response.delete_cookie(
        key="refresh_token",
        httponly=True,
        secure=not settings.is_development,
        samesite="lax",
        path="/api/v1/auth",
    )
    response.delete_cookie(
        key="csrf_token",
        httponly=False,
        secure=not settings.is_development,
        samesite="lax",
        path="/",
    )


@router.post("/register", response_model=UserResponse, status_code=201)
@limiter.limit(f"{settings.rate_limit_auth_per_minute}/minute")
async def register(
    request: Request,
    body: RegisterRequest,
    db: AsyncSession = Depends(get_db),
):
    """Register a new user account."""
    auth_service = AuthService(db)
    return await auth_service.register(
        body.email,
        body.password,
        body.full_name,
        ip=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )


@router.post("/login", response_model=TokenResponse)
@limiter.limit(f"{settings.rate_limit_auth_per_minute}/minute")
async def login(
    request: Request,
    response: Response,
    body: LoginRequest,
    db: AsyncSession = Depends(get_db),
):
    """Authenticate a user. Returns access token in body, refresh token in cookie."""
    auth_service = AuthService(db)
    access_token, refresh_token, _user = await auth_service.login(
        body.email,
        body.password,
        user_agent=request.headers.get("user-agent"),
        ip=request.client.host if request.client else None,
    )
    _set_auth_cookies(response, refresh_token)
    return TokenResponse(
        access_token=access_token,
        expires_in=settings.access_token_expire_minutes * 60,
    )


@router.post("/refresh", response_model=TokenResponse)
async def refresh(
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
    refresh_token: str | None = Cookie(None),
    csrf_cookie: str | None = Cookie(None, alias="csrf_token"),
    x_csrf_token: str | None = Header(None, alias="X-CSRF-Token"),
):
    """Rotate the refresh token and issue a new access token (CSRF-protected)."""
    if not refresh_token:
        raise AuthenticationError("No refresh token provided")
    if csrf_cookie and not verify_csrf_token(csrf_cookie, x_csrf_token):
        raise PermissionDeniedError("Invalid CSRF token")

    auth_service = AuthService(db)
    access_token, new_refresh_token = await auth_service.refresh_tokens(
        refresh_token,
        user_agent=request.headers.get("user-agent"),
        ip=request.client.host if request.client else None,
    )
    _set_auth_cookies(response, new_refresh_token)
    return TokenResponse(
        access_token=access_token,
        expires_in=settings.access_token_expire_minutes * 60,
    )


@router.post("/logout", response_model=MessageResponse)
async def logout(
    response: Response,
    db: AsyncSession = Depends(get_db),
    refresh_token: str | None = Cookie(None),
    csrf_cookie: str | None = Cookie(None, alias="csrf_token"),
    x_csrf_token: str | None = Header(None, alias="X-CSRF-Token"),
):
    """Revoke the current refresh token and clear cookies (CSRF-protected)."""
    if csrf_cookie and not verify_csrf_token(csrf_cookie, x_csrf_token):
        raise PermissionDeniedError("Invalid CSRF token")
    if refresh_token:
        auth_service = AuthService(db)
        await auth_service.logout(refresh_token)
    _clear_auth_cookies(response)
    return MessageResponse(message="Logged out successfully")


@router.post("/logout-all", response_model=MessageResponse)
async def logout_all(
    request: Request,
    response: Response,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Revoke all refresh tokens for the current user."""
    auth_service = AuthService(db)
    await auth_service.logout_all(
        current_user.id,
        ip=request.client.host if request.client else None,
    )
    _clear_auth_cookies(response)
    return MessageResponse(message="All sessions have been revoked")


@router.get("/me", response_model=UserResponse)
async def get_me(
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get the current authenticated user."""
    result = await db.execute(select(User).where(User.id == current_user.id))
    return result.scalar_one()


@router.post("/change-password", response_model=MessageResponse)
async def change_password(
    request: Request,
    body: ChangePasswordRequest,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Change the current user's password. Revokes all sessions."""
    auth_service = AuthService(db)
    await auth_service.change_password(
        current_user.id,
        body.current_password,
        body.new_password,
        ip=request.client.host if request.client else None,
    )
    return MessageResponse(message="Password changed. All sessions have been revoked.")


@router.post("/forgot-password", response_model=MessageResponse)
@limiter.limit(f"{settings.rate_limit_auth_per_minute}/minute")
async def forgot_password(
    request: Request,
    body: ForgotPasswordRequest,
    db: AsyncSession = Depends(get_db),
):
    """Send a password reset email. Always returns success (no email enumeration)."""
    auth_service = AuthService(db)
    await auth_service.forgot_password(body.email)
    return MessageResponse(
        message="If an account exists with that email, a reset link has been sent."
    )


@router.post("/reset-password", response_model=MessageResponse)
@limiter.limit(f"{settings.rate_limit_auth_per_minute}/minute")
async def reset_password(
    request: Request,
    body: ResetPasswordRequest,
    db: AsyncSession = Depends(get_db),
):
    """Reset password using a reset token."""
    auth_service = AuthService(db)
    await auth_service.reset_password(
        body.token,
        body.new_password,
        ip=request.client.host if request.client else None,
    )
    return MessageResponse(message="Password has been reset. Please log in.")


@router.post("/verify-email", response_model=MessageResponse)
async def verify_email(
    body: VerifyEmailRequest,
    db: AsyncSession = Depends(get_db),
):
    """Verify a user's email address."""
    auth_service = AuthService(db)
    await auth_service.verify_email(body.token)
    return MessageResponse(message="Email verified successfully")


@router.get("/google/config", response_model=GoogleAuthConfigResponse)
async def google_auth_config():
    """Return whether Google Sign-In is configured on the server."""
    return GoogleAuthConfigResponse(enabled=get_settings().google_oauth_enabled)


@router.get("/google/url", response_model=GoogleAuthUrlResponse)
@limiter.limit(f"{settings.rate_limit_auth_per_minute}/minute")
async def google_auth_url(
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """Generate a Google OAuth 2.0 authorization URL."""
    auth_service = AuthService(db)
    url, state = await auth_service.get_google_auth_url()
    return GoogleAuthUrlResponse(url=url, state=state)


@router.post("/google/callback", response_model=TokenResponse)
@limiter.limit(f"{settings.rate_limit_auth_per_minute}/minute")
async def google_auth_callback(
    request: Request,
    response: Response,
    body: GoogleCallbackRequest,
    db: AsyncSession = Depends(get_db),
):
    """Exchange Google OAuth code for a SocialPilot AI session."""
    auth_service = AuthService(db)
    access_token, refresh_token, _user = await auth_service.authenticate_google(
        body.code,
        body.state,
        user_agent=request.headers.get("user-agent"),
        ip=request.client.host if request.client else None,
    )
    _set_auth_cookies(response, refresh_token)
    return TokenResponse(
        access_token=access_token,
        expires_in=settings.access_token_expire_minutes * 60,
    )
