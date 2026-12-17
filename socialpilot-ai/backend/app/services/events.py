"""Internal domain event bus (extension point for Part 3 AI & Part 4 CRM)."""

from collections.abc import Awaitable, Callable
from typing import Any
from uuid import UUID

import structlog

logger = structlog.get_logger(__name__)

EventHandler = Callable[[dict[str, Any]], Awaitable[None]]
_subscribers: dict[str, list[EventHandler]] = {}


def subscribe_domain_event(event_name: str, handler: EventHandler) -> None:
    """Register an async handler for a domain event (idempotent)."""
    handlers = _subscribers.setdefault(event_name, [])
    if handler not in handlers:
        handlers.append(handler)


async def emit_domain_event(event_name: str, payload: dict[str, Any]) -> None:
    """Dispatch an internal domain event to all registered handlers."""
    for handler in _subscribers.get(event_name, []):
        try:
            await handler(payload)
        except Exception as exc:
            await logger.aerror(
                "domain_event_handler_failed",
                event_name=event_name,
                error=str(exc),
            )


async def emit_inbound_message_stored(
    *,
    business_id: UUID,
    conversation_id: UUID,
    message_id: UUID,
) -> None:
    """Extension point emitted after an inbound customer message commits.

    Part 2: Realtime layer notifies active inbox clients.
    Part 3: AI pipeline subscribes here to evaluate auto-reply rules.
    """
    await emit_domain_event(
        "inbound_message_stored",
        {
            "business_id": str(business_id),
            "conversation_id": str(conversation_id),
            "message_id": str(message_id),
        },
    )
