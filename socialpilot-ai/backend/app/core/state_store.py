"""Redis-backed ephemeral state store, SSE pub/sub, and outbound rate limiter.

Falls back cleanly to in-process memory when Redis is configured as `memory://`
(or unreachable in unit tests).
"""

import asyncio
import json
import time
from typing import Any

from app.core.config import get_settings

# Process-local fallback stores for unit/API tests using `memory://`
_mem_kv: dict[str, tuple[str, float]] = {}
_mem_rate: dict[str, list[float]] = {}
_mem_pubsub_subscribers: dict[str, set[asyncio.Queue[str]]] = {}


def _is_memory_mode() -> bool:
    url = get_settings().redis_url
    return not url or url.startswith("memory://")


async def kv_set_json(key: str, value: dict[str, Any], ttl_seconds: int) -> None:
    payload = json.dumps(value)
    if _is_memory_mode():
        _mem_kv[key] = (payload, time.time() + ttl_seconds)
        return
    try:
        import redis.asyncio as aioredis
        r = aioredis.from_url(get_settings().redis_url, socket_connect_timeout=2)
        await r.setex(key, ttl_seconds, payload)
        await r.aclose()
    except Exception:
        _mem_kv[key] = (payload, time.time() + ttl_seconds)


async def kv_getdel_json(key: str) -> dict[str, Any] | None:
    """Atomically read and delete a single-use JSON entry (e.g. OAuth state / SSE ticket)."""
    if _is_memory_mode():
        entry = _mem_kv.pop(key, None)
        if not entry:
            return None
        raw, expires_at = entry
        if time.time() > expires_at:
            return None
        return json.loads(raw)

    try:
        import redis.asyncio as aioredis
        r = aioredis.from_url(get_settings().redis_url, socket_connect_timeout=2)
        raw = await r.getdel(key)
        await r.aclose()
        if raw is None:
            return None
        return json.loads(raw)
    except Exception:
        entry = _mem_kv.pop(key, None)
        if not entry:
            return None
        raw_str, expires_at = entry
        if time.time() > expires_at:
            return None
        return json.loads(raw_str)


async def kv_get_json(key: str) -> dict[str, Any] | None:
    if _is_memory_mode():
        entry = _mem_kv.get(key)
        if not entry:
            return None
        raw, expires_at = entry
        if time.time() > expires_at:
            _mem_kv.pop(key, None)
            return None
        return json.loads(raw)

    try:
        import redis.asyncio as aioredis
        r = aioredis.from_url(get_settings().redis_url, socket_connect_timeout=2)
        raw = await r.get(key)
        await r.aclose()
        return json.loads(raw) if raw else None
    except Exception:
        entry = _mem_kv.get(key)
        if not entry:
            return None
        raw_str, expires_at = entry
        if time.time() > expires_at:
            _mem_kv.pop(key, None)
            return None
        return json.loads(raw_str)


async def check_outbound_account_rate_limit(account_id: str) -> tuple[bool, int]:
    """Enforce per-account outbound rate limit. Returns (allowed, retry_after_seconds)."""
    limit = get_settings().outbound_message_rate_per_minute
    key = f"outbound_rl:{account_id}"
    now = time.time()

    if _is_memory_mode():
        hits = [t for t in _mem_rate.get(key, []) if now - t < 60]
        if len(hits) >= limit:
            _mem_rate[key] = hits
            return False, max(1, int(60 - (now - hits[0])))
        hits.append(now)
        _mem_rate[key] = hits
        return True, 0

    try:
        import redis.asyncio as aioredis
        r = aioredis.from_url(get_settings().redis_url, socket_connect_timeout=2)
        count = await r.incr(key)
        if count == 1:
            await r.expire(key, 60)
        ttl = await r.ttl(key)
        await r.aclose()
        if count > limit:
            return False, max(1, int(ttl or 60))
        return True, 0
    except Exception:
        return True, 0


# --- Realtime SSE Pub/Sub ---


async def publish_sse_event(business_id: str, event_payload: dict[str, Any]) -> None:
    """Publish a realtime event to all listeners of a business workspace."""
    channel = f"sse:business:{business_id}"
    message = json.dumps(event_payload, default=str)

    # Always notify in-process subscribers (useful for tests & single-worker mode)
    for q in list(_mem_pubsub_subscribers.get(channel, set())):
        try:
            q.put_nowait(message)
        except asyncio.QueueFull:
            pass

    if not _is_memory_mode():
        try:
            import redis.asyncio as aioredis
            r = aioredis.from_url(get_settings().redis_url, socket_connect_timeout=2)
            await r.publish(channel, message)
            await r.aclose()
        except Exception:
            pass


def subscribe_memory_channel(channel: str) -> asyncio.Queue[str]:
    q: asyncio.Queue[str] = asyncio.Queue(maxsize=200)
    _mem_pubsub_subscribers.setdefault(channel, set()).add(q)
    return q


def unsubscribe_memory_channel(channel: str, q: asyncio.Queue[str]) -> None:
    subs = _mem_pubsub_subscribers.get(channel)
    if subs:
        subs.discard(q)
        if not subs:
            _mem_pubsub_subscribers.pop(channel, None)
