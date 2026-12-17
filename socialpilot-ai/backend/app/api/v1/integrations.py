"""Social integration OAuth & dev mock endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.core.dependencies import TenantContext, require_permission
from app.core.exceptions import NotFoundError, NotImplementedForPlatformError
from app.integrations.social.meta import META_FACEBOOK_SCOPES, META_INSTAGRAM_SCOPES
from app.models.domain import WebhookEvent
from app.repositories import SocialAccountRepository
from app.schemas.social import (
    MetaCallbackResponse,
    MetaConnectResponse,
    MockConnectRequest,
    MockInboundMessageRequest,
    SelectMetaAccountsRequest,
    SocialAccountResponse,
)
from app.services.social import SocialService
from app.services.webhook import WebhookService, compute_deterministic_event_id

router = APIRouter()


@router.post("/meta/connect", response_model=MetaConnectResponse)
async def meta_connect(
    platform: str = Query("facebook", pattern="^(facebook|instagram)$"),
    ctx: Annotated[TenantContext, Depends(require_permission("accounts.connect"))] = ...,  # type: ignore[assignment]
    db: AsyncSession = Depends(get_db),
):
    """Initiate Meta OAuth 2.0 flow and return authorization URL."""
    service = SocialService(db, ctx)
    scopes = META_INSTAGRAM_SCOPES if platform == "instagram" else META_FACEBOOK_SCOPES
    return await service.initiate_meta_connect(platform=platform, scopes=scopes)


@router.get("/meta/callback", response_model=MetaCallbackResponse)
async def meta_callback(
    code: str | None = Query(None),
    state: str | None = Query(None),
    error: str | None = Query(None),
    error_description: str | None = Query(None),
    ctx: Annotated[TenantContext, Depends(require_permission("accounts.connect"))] = ...,  # type: ignore[assignment]
    db: AsyncSession = Depends(get_db),
):
    """Handle Meta OAuth callback, validate state, and return connectable Pages/IG."""
    service = SocialService(db, ctx)
    return await service.handle_meta_callback(
        code=code,
        state=state,
        error=error,
        error_description=error_description,
    )


@router.post("/meta/accounts/select", response_model=list[SocialAccountResponse])
async def meta_select_accounts(
    body: SelectMetaAccountsRequest,
    ctx: Annotated[TenantContext, Depends(require_permission("accounts.connect"))] = ...,  # type: ignore[assignment]
    db: AsyncSession = Depends(get_db),
):
    """Connect selected Facebook Pages and Instagram Professional accounts."""
    service = SocialService(db, ctx)
    choices = [c.model_dump() for c in body.accounts]
    return await service.select_meta_accounts(body.selection_token, choices)


@router.post("/mock/connect", response_model=SocialAccountResponse, status_code=201)
async def mock_connect(
    body: MockConnectRequest,
    ctx: Annotated[TenantContext, Depends(require_permission("accounts.connect"))] = ...,  # type: ignore[assignment]
    db: AsyncSession = Depends(get_db),
):
    """Connect a clearly labelled development MockAdapter account (dev/test only)."""
    service = SocialService(db, ctx)
    return await service.connect_mock_account(body.display_name, body.username)


@router.post("/mock/simulate-inbound")
async def mock_simulate_inbound(
    body: MockInboundMessageRequest,
    ctx: Annotated[TenantContext, Depends(require_permission("accounts.view"))] = ...,  # type: ignore[assignment]
    db: AsyncSession = Depends(get_db),
):
    """Dev-only endpoint to inject a simulated inbound customer message into the inbox."""
    settings = get_settings()
    if settings.is_production or not settings.enable_mock_social_adapter:
        raise NotImplementedForPlatformError("mock", "disabled in production")

    repo = SocialAccountRepository(db, ctx)
    account = await repo.get_by_id(body.social_account_id)
    if not account or account.platform != "mock":
        raise NotFoundError("Mock SocialAccount", str(body.social_account_id))

    import time
    import uuid

    ts_ms = int(time.time() * 1000)
    mid = f"mock_in_{uuid.uuid4().hex[:12]}"
    payload = {
        "object": "page",
        "entry": [
            {
                "id": account.platform_account_id,
                "time": ts_ms,
                "messaging": [
                    {
                        "sender": {
                            "id": account.platform_account_id if body.is_echo else body.sender_id
                        },
                        "recipient": {
                            "id": body.sender_id if body.is_echo else account.platform_account_id
                        },
                        "timestamp": ts_ms,
                        "message": {
                            "mid": mid,
                            "text": body.body,
                            "is_echo": body.is_echo,
                        },
                    }
                ],
            }
        ],
    }

    # Normalize via MockAdapter & process through the real WebhookService pipeline
    event_id = compute_deterministic_event_id("mock", payload)
    we = WebhookEvent(
        provider="mock",
        event_id=event_id,
        event_type="mock_message",
        business_id=ctx.business_id,
        payload=payload,
        signature_valid=True,
        status="received",
    )
    db.add(we)
    await db.commit()

    # Override object/platform to mock so WebhookService resolves the mock account
    from app.integrations.dev.mock_adapter import MockAdapter
    from app.integrations.social.base import InboundMessageEvent

    mock_adapter = MockAdapter()
    norm = mock_adapter.parse_webhook_event({
        "platform_account_id": account.platform_account_id,
        "sender_id": body.sender_id,
        "platform_message_id": mid,
        "body": body.body,
        "is_echo": body.is_echo,
    })

    wsvc = WebhookService(db)
    sse_notifications = []
    domain_events = []
    for ev in norm:
        if isinstance(ev, InboundMessageEvent):
            await wsvc._handle_message_event(account, ev, sse_notifications, domain_events)
    we.status = "processed"
    await db.commit()

    from app.core.state_store import publish_sse_event
    from app.services.events import emit_inbound_message_stored

    for bid, sse_payload in sse_notifications:
        await publish_sse_event(bid, sse_payload)
    for bid_u, cid_u, mid_u in domain_events:
        await emit_inbound_message_stored(
            business_id=bid_u, conversation_id=cid_u, message_id=mid_u
        )

    return {"status": "simulated", "platform_message_id": mid, "event_id": event_id}
