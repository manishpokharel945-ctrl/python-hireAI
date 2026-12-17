"""Server-Sent Events (SSE) realtime stream scoped by business & user permissions."""

import asyncio
import json
import secrets
from collections.abc import AsyncGenerator
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse

from app.core.config import get_settings
from app.core.dependencies import TenantContext, require_any_permission
from app.core.exceptions import AuthenticationError
from app.core.state_store import (
    kv_getdel_json,
    kv_set_json,
    subscribe_memory_channel,
    unsubscribe_memory_channel,
)
from app.schemas.inbox import SSETicketResponse

router = APIRouter()


def _event_visible_to_user(
    payload: dict, user_id: str, can_view_all: bool
) -> bool:
    """Enforce conversation-level visibility on realtime SSE events."""
    if can_view_all:
        return True
    etype = payload.get("type", "")
    if etype in ("account.status_changed",):
        return True
    assigned_to = payload.get("assigned_to")
    return assigned_to == user_id


@router.post("/ticket", response_model=SSETicketResponse)
async def create_sse_ticket(
    ctx: Annotated[
        TenantContext,
        Depends(require_any_permission("inbox.view_all", "inbox.view_assigned", "accounts.view")),
    ],
):
    """Issue a short-lived, single-use SSE connection ticket bound to workspace & permissions."""
    settings = get_settings()
    ticket = secrets.token_urlsafe(32)
    await kv_set_json(
        f"sse_ticket:{ticket}",
        {
            "user_id": str(ctx.user_id),
            "business_id": str(ctx.business_id),
            "can_view_all": ctx.has_permission("inbox.view_all"),
        },
        settings.sse_ticket_ttl_seconds,
    )
    return SSETicketResponse(ticket=ticket, expires_in=settings.sse_ticket_ttl_seconds)


@router.get("/events")
async def stream_events(
    request: Request,
    ticket: str = Query(..., min_length=16),
):
    """Stream tenant-scoped realtime events over Server-Sent Events."""
    ticket_data = await kv_getdel_json(f"sse_ticket:{ticket}")
    if not ticket_data:
        raise AuthenticationError("Invalid or expired SSE stream ticket")

    business_id = ticket_data["business_id"]
    user_id = ticket_data["user_id"]
    can_view_all = bool(ticket_data.get("can_view_all", False))
    channel = f"sse:business:{business_id}"
    settings = get_settings()

    async def event_generator() -> AsyncGenerator[str, None]:
        mem_q = subscribe_memory_channel(channel)
        redis_client = None
        pubsub = None

        if settings.redis_url and not settings.redis_url.startswith("memory://"):
            try:
                import redis.asyncio as aioredis
                redis_client = aioredis.from_url(settings.redis_url, socket_connect_timeout=2)
                pubsub = redis_client.pubsub()
                await pubsub.subscribe(channel)
            except Exception:
                pubsub = None

        try:
            yield "retry: 3000\n\n"
            while True:
                if await request.is_disconnected():
                    break

                raw_msg: str | None = None
                # Check Redis pubsub first if connected
                if pubsub is not None:
                    try:
                        msg = await pubsub.get_message(ignore_subscribe_messages=True, timeout=0.2)
                        if msg and msg.get("data"):
                            data = msg["data"]
                            raw_msg = data.decode("utf-8") if isinstance(data, bytes) else str(data)
                    except Exception:
                        pass

                # Check in-memory queue as well
                if raw_msg is None:
                    try:
                        raw_msg = await asyncio.wait_for(mem_q.get(), timeout=0.3 if pubsub else 15.0)
                    except asyncio.TimeoutError:
                        yield ": keepalive\n\n"
                        continue

                if raw_msg:
                    try:
                        parsed = json.loads(raw_msg)
                    except Exception:
                        continue
                    if not _event_visible_to_user(parsed, user_id, can_view_all):
                        continue
                    eid = parsed.get("id", "")
                    etype = parsed.get("type", "message")
                    yield f"id: {eid}\nevent: {etype}\ndata: {raw_msg}\n\n"
        finally:
            unsubscribe_memory_channel(channel, mem_q)
            if pubsub is not None:
                try:
                    await pubsub.unsubscribe(channel)
                    await pubsub.aclose()
                except Exception:
                    pass
            if redis_client is not None:
                try:
                    await redis_client.aclose()
                except Exception:
                    pass

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
