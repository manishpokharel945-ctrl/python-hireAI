"""Payment provider abstract interface (Section 4).

Real payment provider integrations (eSewa, Khalti, Stripe) are added in Part 4
after credentials and business eligibility are confirmed.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from uuid import UUID

from app.core.exceptions import PaymentNotConfiguredError


@dataclass
class CheckoutSessionResult:
    checkout_url: str
    provider_session_id: str


class PaymentProvider(ABC):
    """Abstract payment provider interface."""

    @abstractmethod
    async def create_checkout_session(
        self,
        *,
        business_id: UUID,
        plan_code: str,
        success_url: str,
        cancel_url: str,
    ) -> CheckoutSessionResult:
        """Create a checkout session for a subscription upgrade."""
        ...

    @abstractmethod
    async def cancel_subscription(self, provider_subscription_id: str) -> bool:
        """Cancel a remote subscription."""
        ...

    @abstractmethod
    async def verify_webhook(self, payload: bytes, signature: str) -> dict:
        """Verify and parse an incoming payment webhook."""
        ...


class UnconfiguredPaymentProvider(PaymentProvider):
    """Default payment provider when no real gateway is configured."""

    async def create_checkout_session(
        self,
        *,
        business_id: UUID,
        plan_code: str,
        success_url: str,
        cancel_url: str,
    ) -> CheckoutSessionResult:
        raise PaymentNotConfiguredError()

    async def cancel_subscription(self, provider_subscription_id: str) -> bool:
        raise PaymentNotConfiguredError()

    async def verify_webhook(self, payload: bytes, signature: str) -> dict:
        raise PaymentNotConfiguredError()


def get_payment_provider() -> PaymentProvider:
    """Return the configured payment provider."""
    return UnconfiguredPaymentProvider()
