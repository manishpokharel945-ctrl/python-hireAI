"""Meta Webhooks & Privacy Callbacks API router."""

import hmac

import structlog
from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request
from fastapi.responses import JSONResponse, PlainTextResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.services.webhook import WebhookService

router = APIRouter()
logger = structlog.get_logger(__name__)


@router.get("/meta")
async def verify_meta_webhook(
    hub_mode: str | None = Query(None, alias="hub.mode"),
    hub_verify_token: str | None = Query(None, alias="hub.verify_token"),
    hub_challenge: str | None = Query(None, alias="hub.challenge"),
):
    """Meta webhook verification handshake."""
    settings = get_settings()
    expected = settings.meta_webhook_verify_token
    if (
        hub_mode == "subscribe"
        and expected
        and hub_verify_token
        and hmac.compare_digest(hub_verify_token, expected)
        and hub_challenge is not None
    ):
        return PlainTextResponse(content=hub_challenge, status_code=200)
    raise HTTPException(status_code=403, detail="Webhook verification failed")


@router.post("/meta")
async def receive_meta_webhook(
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """Verify signature, persist raw event idempotently, and dispatch Celery task."""
    raw_body = await request.body()
    headers = dict(request.headers)

    service = WebhookService(db)
    event_ids = await service.ingest_meta_webhook(headers, raw_body)

    for eid in event_ids:
        try:
            from app.workers.tasks import process_webhook_event
            process_webhook_event.delay(str(eid))
        except Exception as exc:
            await logger.awarning(
                "webhook_celery_enqueue_failed",
                webhook_event_id=str(eid),
                error=str(exc),
            )

    return JSONResponse(status_code=200, content={"status": "received", "events": len(event_ids)})


@router.post("/meta/data-deletion")
async def meta_data_deletion_callback(
    signed_request: str = Form(...),
    db: AsyncSession = Depends(get_db),
):
    """Meta User Data Deletion Callback endpoint."""
    service = WebhookService(db)
    return await service.handle_data_deletion(signed_request)


@router.get("/meta/data-deletion/status")
async def meta_data_deletion_status(
    code: str = Query(...),
    db: AsyncSession = Depends(get_db),
):
    """Check status of a Meta data deletion request by confirmation code."""
    service = WebhookService(db)
    status = await service.get_data_deletion_status(code)
    if not status:
        raise HTTPException(status_code=404, detail="Deletion request not found")
    return status


@router.post("/meta/deauthorize")
async def meta_deauthorize_callback(
    signed_request: str = Form(...),
    db: AsyncSession = Depends(get_db),
):
    """Meta Deauthorize Callback URL."""
    service = WebhookService(db)
    await service.handle_deauthorization(signed_request)
    return {"status": "ok"}
