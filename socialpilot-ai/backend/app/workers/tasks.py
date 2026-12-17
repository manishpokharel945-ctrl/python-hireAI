"""Celery worker tasks — webhooks, outbound message dispatch, daily health checks."""

import asyncio
import random
from datetime import datetime, timezone
from uuid import UUID

import structlog
from sqlalchemy import select, text

from app.core.database import async_session_factory
from app.core.dependencies import set_rls_context
from app.integrations.social.registry import get_adapter
from app.models.domain import AccountInsightsDaily, SocialAccount
from app.services.ai_engine import process_inbound_message_ai_async
from app.services.inbox import dispatch_outbound_message_async
from app.services.knowledge_pipeline import process_knowledge_document_async
from app.services.webhook import WebhookService
from app.workers.celery_app import celery_app

logger = structlog.get_logger(__name__)


def _run_async(coro):
    return asyncio.run(coro)


@celery_app.task(
    bind=True,
    name="app.workers.tasks.process_webhook_event",
    max_retries=5,
)
def process_webhook_event(self, webhook_event_id: str) -> dict:
    """Process an incoming webhook event asynchronously with exponential backoff."""

    async def _run():
        async with async_session_factory() as db:
            svc = WebhookService(db)
            await svc.process_webhook_event(UUID(webhook_event_id))

    try:
        _run_async(_run())
        return {"status": "processed", "webhook_event_id": webhook_event_id}
    except Exception as exc:
        attempt = self.request.retries
        if attempt < self.max_retries:
            delay = min(300, (2 ** attempt) * 5 + random.randint(1, 5))
            raise self.retry(exc=exc, countdown=delay)
        return {"status": "failed", "error": str(exc)}


@celery_app.task(
    bind=True,
    name="app.workers.tasks.dispatch_outbound_message",
    max_retries=4,
)
def dispatch_outbound_message(self, business_id: str, message_id: str) -> dict:
    """Send a queued outbound reply through the social platform adapter."""
    is_final = self.request.retries >= self.max_retries

    async def _run():
        async with async_session_factory() as db:
            return await dispatch_outbound_message_async(
                db,
                UUID(business_id),
                UUID(message_id),
                is_final_attempt=is_final,
            )

    succeeded, should_retry = _run_async(_run())
    if not succeeded and should_retry and not is_final:
        attempt = self.request.retries
        delay = min(180, (2 ** attempt) * 5 + random.randint(1, 5))
        raise self.retry(countdown=delay)
    return {"succeeded": succeeded, "message_id": message_id}


@celery_app.task(name="app.workers.tasks.check_social_connections_health")
def check_social_connections_health() -> dict:
    """Daily Beat job: check token expiry and connection health for all connected accounts."""

    async def _run() -> int:
        checked = 0
        async with async_session_factory() as db:
            dialect = db.bind.dialect.name if db.bind else "postgresql"
            if dialect == "postgresql":
                await db.execute(text("SELECT set_config('app.bypass_rls', 'on', true)"))
            res = await db.execute(
                select(SocialAccount).where(SocialAccount.status != "disconnected")
            )
            accounts = list(res.scalars().all())
            if dialect == "postgresql":
                await db.execute(text("SELECT set_config('app.bypass_rls', 'off', true)"))

            for acc in accounts:
                await set_rls_context(db, business_id=acc.business_id)
                try:
                    adapter = get_adapter(acc.platform)
                    health = await adapter.check_connection_status(acc)
                    acc.status = health.status
                    acc.last_error = health.error
                    acc.last_synced_at = datetime.now(timezone.utc)
                    checked += 1
                except Exception as exc:
                    acc.last_error = str(exc)
            await db.commit()
        return checked

    count = _run_async(_run())
    return {"checked": count}


@celery_app.task(name="app.workers.tasks.process_knowledge_document")
def process_knowledge_document(business_id: str, document_id: str) -> dict:
    """Ingest, chunk, and embed a knowledge document asynchronously."""

    async def _run():
        async with async_session_factory() as db:
            await process_knowledge_document_async(
                db, UUID(business_id), UUID(document_id)
            )

    _run_async(_run())
    return {"status": "completed", "document_id": document_id}


@celery_app.task(name="app.workers.tasks.process_inbound_message_ai")
def process_inbound_message_ai(
    business_id: str,
    conversation_id: str,
    message_id: str,
) -> dict:
    """Run LangGraph AI classification, RAG retrieval, and policy decision for an inbound message."""

    async def _run():
        async with async_session_factory() as db:
            return await process_inbound_message_ai_async(
                db,
                UUID(business_id),
                UUID(conversation_id),
                UUID(message_id),
            )

    return _run_async(_run())


@celery_app.task(name="app.workers.tasks.sync_platform_insights")
def sync_platform_insights() -> dict:
    """Fetch Meta account insights when permissions are available and store traceable snapshots."""

    async def _run():
        synced = 0
        async with async_session_factory() as db:
            dialect = db.bind.dialect.name if db.bind else "postgresql"
            if dialect == "postgresql":
                await db.execute(text("SELECT set_config('app.bypass_rls', 'on', true)"))
            result = await db.execute(
                select(SocialAccount).where(
                    SocialAccount.status == "connected",
                    SocialAccount.platform.in_(["facebook", "instagram"]),
                )
            )
            accounts = list(result.scalars().all())
            if dialect == "postgresql":
                await db.execute(text("SELECT set_config('app.bypass_rls', 'off', true)"))
            for account in accounts:
                await set_rls_context(db, business_id=account.business_id)
                try:
                    adapter = get_adapter(account.platform)
                    payload = await adapter.fetch_insights(account, "day")
                    for item in payload.get("data", []):
                        values = item.get("values", [])
                        if not values:
                            continue
                        latest = values[-1]
                        value = latest.get("value", 0)
                        if isinstance(value, dict):
                            value = sum(float(v) for v in value.values() if isinstance(v, (int, float)))
                        db.add(AccountInsightsDaily(
                            business_id=account.business_id,
                            social_account_id=account.id,
                            metric_name=item.get("name", "unknown"),
                            metric_value=float(value),
                            period=item.get("period", "day"),
                            metric_date=datetime.now(timezone.utc),
                            raw_payload=item,
                        ))
                        synced += 1
                except Exception as exc:
                    logger.warning(
                        "platform_insights_sync_failed",
                        social_account_id=str(account.id),
                        error=str(exc),
                    )
            await db.commit()
        return synced

    return {"synced": _run_async(_run())}


@celery_app.task(name="app.workers.tasks.process_due_scheduled_posts")
def process_due_scheduled_posts() -> dict:
    """Publish posts whose scheduled time has arrived."""

    async def _run():
        async with async_session_factory() as db:
            await set_rls_context(db)
            from app.services.content import process_due_scheduled_posts as process_posts
            return await process_posts(db)

    processed = _run_async(_run())
    return {"processed": processed}
