"""Application-level exceptions with standard error format."""

from typing import Any


class AppException(Exception):
    """Base exception for all application errors."""

    def __init__(
        self,
        status_code: int = 500,
        error_code: str = "INTERNAL_ERROR",
        message: str = "An internal error occurred",
        details: dict[str, Any] | None = None,
    ):
        self.status_code = status_code
        self.error_code = error_code
        self.message = message
        self.details = details
        super().__init__(message)


class AuthenticationError(AppException):
    """Raised when authentication fails."""

    def __init__(self, message: str = "Authentication required", details: dict[str, Any] | None = None):
        super().__init__(
            status_code=401,
            error_code="AUTH_REQUIRED",
            message=message,
            details=details,
        )


class InvalidTokenError(AppException):
    """Raised when a token is invalid or expired."""

    def __init__(self, message: str = "Invalid or expired token", error_code: str = "AUTH_INVALID_TOKEN"):
        super().__init__(
            status_code=401,
            error_code=error_code,
            message=message,
        )


class TokenExpiredError(InvalidTokenError):
    """Raised when a token has expired."""

    def __init__(self):
        super().__init__(
            message="Token has expired",
            error_code="AUTH_TOKEN_EXPIRED",
        )


class RefreshTokenReuseError(AppException):
    """Raised when a revoked refresh token is reused (potential theft)."""

    def __init__(self):
        super().__init__(
            status_code=401,
            error_code="AUTH_REFRESH_REUSE",
            message="Token reuse detected — all sessions have been revoked for security",
        )


class PermissionDeniedError(AppException):
    """Raised when a user lacks the required permission."""

    def __init__(self, permission: str | None = None):
        detail = f"Missing permission: {permission}" if permission else "Permission denied"
        super().__init__(
            status_code=403,
            error_code="PERMISSION_DENIED",
            message=detail,
        )


class NotFoundError(AppException):
    """Raised when a requested resource does not exist."""

    def __init__(self, entity: str = "Resource", entity_id: str | None = None):
        msg = f"{entity} not found"
        if entity_id:
            msg = f"{entity} '{entity_id}' not found"
        super().__init__(
            status_code=404,
            error_code="NOT_FOUND",
            message=msg,
        )


class ConflictError(AppException):
    """Raised on duplicate or conflicting data."""

    def __init__(self, message: str = "Resource already exists"):
        super().__init__(
            status_code=409,
            error_code="CONFLICT",
            message=message,
        )


class BusinessNotFoundError(AppException):
    """Raised when the specified business does not exist or the user has no access."""

    def __init__(self):
        super().__init__(
            status_code=404,
            error_code="BUSINESS_NOT_FOUND",
            message="Business not found or you do not have access",
        )


class BusinessAccessDeniedError(AppException):
    """Raised when a user is not a member of the business."""

    def __init__(self):
        super().__init__(
            status_code=403,
            error_code="BUSINESS_ACCESS_DENIED",
            message="You are not a member of this business",
        )


class TenantMismatchError(AppException):
    """Raised when a cross-tenant access attempt is detected."""

    def __init__(self):
        super().__init__(
            status_code=403,
            error_code="TENANT_MISMATCH",
            message="Access denied — tenant mismatch",
        )


class RateLimitedError(AppException):
    """Raised when rate limit is exceeded."""

    def __init__(self, retry_after: int | None = None):
        details = {"retry_after_seconds": retry_after} if retry_after else None
        super().__init__(
            status_code=429,
            error_code="RATE_LIMITED",
            message="Too many requests — please try again later",
            details=details,
        )


class EntitlementExceededError(AppException):
    """Raised when a subscription entitlement limit is reached."""

    def __init__(self, limit_name: str, current: int, maximum: int):
        super().__init__(
            status_code=403,
            error_code="ENTITLEMENT_EXCEEDED",
            message=f"Plan limit reached for {limit_name}: {current}/{maximum}",
            details={"limit": limit_name, "current": current, "maximum": maximum},
        )


class PaymentNotConfiguredError(AppException):
    """Raised when a payment operation is attempted but no provider is configured."""

    def __init__(self):
        super().__init__(
            status_code=503,
            error_code="PAYMENT_NOT_CONFIGURED",
            message="Payment provider is not configured — contact the administrator",
        )


class ValidationError(AppException):
    """Raised for custom validation errors beyond Pydantic."""

    def __init__(self, message: str, details: dict[str, Any] | None = None):
        super().__init__(
            status_code=422,
            error_code="VALIDATION_ERROR",
            message=message,
            details=details,
        )


class InvalidStateTransitionError(AppException):
    """Raised when a workflow/conversation status transition is invalid."""

    def __init__(self, current: str, target: str):
        super().__init__(
            status_code=409,
            error_code="INVALID_STATE_TRANSITION",
            message=f"Cannot transition from '{current}' to '{target}'",
            details={"current_status": current, "target_status": target},
        )


class NotImplementedForPlatformError(AppException):
    """Raised when an operation or platform is not yet supported."""

    def __init__(self, platform: str, operation: str = "integration"):
        super().__init__(
            status_code=501,
            error_code="NOT_IMPLEMENTED_FOR_PLATFORM",
            message=f"{platform} {operation} is coming soon",
            details={"platform": platform, "operation": operation},
        )


class MessagingWindowClosedError(AppException):
    """Raised when trying to reply outside the platform messaging window."""

    def __init__(self, expired_at: str | None = None):
        super().__init__(
            status_code=422,
            error_code="MESSAGING_WINDOW_CLOSED",
            message="The platform 24-hour customer messaging window has closed. You cannot send a free-form reply until the customer messages again.",
            details={"expired_at": expired_at} if expired_at else {},
        )


class WebhookSignatureError(AppException):
    """Raised when an inbound webhook fails signature verification."""

    def __init__(self):
        super().__init__(
            status_code=401,
            error_code="WEBHOOK_SIGNATURE_INVALID",
            message="Invalid webhook signature",
        )


class SocialTokenError(AppException):
    """Raised when a social account token is expired, revoked, or missing scopes."""

    def __init__(self, message: str = "Social account token expired or revoked", error_code: str = "SOCIAL_TOKEN_EXPIRED"):
        super().__init__(
            status_code=401,
            error_code=error_code,
            message=message,
        )


class SocialAccountConflictError(AppException):
    """Raised when a social account is already connected to another business."""

    def __init__(self, platform: str):
        super().__init__(
            status_code=409,
            error_code="SOCIAL_ACCOUNT_ALREADY_CONNECTED",
            message=f"This {platform} account is already connected to another workspace in SocialPilot AI. Disconnect it from the other workspace first.",
            details={"platform": platform},
        )


class ExternalIntegrationError(AppException):
    """Raised when an upstream social API call fails."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int = 502,
        error_code: str = "EXTERNAL_SERVICE_ERROR",
        retryable: bool = False,
        details: dict[str, Any] | None = None,
    ):
        merged = dict(details or {})
        merged["retryable"] = retryable
        super().__init__(
            status_code=status_code,
            error_code=error_code,
            message=message,
            details=merged,
        )


class AIProviderUnavailableError(AppException):
    """Raised when primary and fallback LLM providers are unavailable or circuit-broken."""

    def __init__(self, message: str = "AI provider is temporarily unavailable"):
        super().__init__(
            status_code=503,
            error_code="AI_PROVIDER_UNAVAILABLE",
            message=message,
        )
