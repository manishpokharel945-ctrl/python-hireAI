"""SocialPilot AI — FastAPI application entry point."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.core.logging import setup_logging
from app.core.middleware import (
    RequestIDMiddleware,
    SecurityHeadersMiddleware,
    setup_error_handlers,
)
from app.core.rate_limit import limiter

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan — startup and shutdown hooks."""
    setup_logging()
    yield


app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    docs_url="/docs" if settings.is_development else None,
    redoc_url="/redoc" if settings.is_development else None,
    openapi_url="/openapi.json" if settings.is_development else None,
    lifespan=lifespan,
)

# --- Middleware (order matters: outermost first) ---
app.add_middleware(RequestIDMiddleware)
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["*"],
    expose_headers=["X-Request-ID"],
)

# Rate limiter
app.state.limiter = limiter

# Error handlers
setup_error_handlers(app)

# --- Routes ---
from app.api.v1 import ai as ai_router  # noqa: E402
from app.api.v1 import auth as auth_router  # noqa: E402
from app.api.v1 import business as business_router  # noqa: E402
from app.api.v1 import conversations as conversations_router  # noqa: E402
from app.api.v1 import crm as crm_router  # noqa: E402
from app.api.v1 import analytics as analytics_router  # noqa: E402
from app.api.v1 import billing as billing_router  # noqa: E402
from app.api.v1 import onboarding as onboarding_router  # noqa: E402
from app.api.v1 import admin as admin_router  # noqa: E402
from app.api.v1 import content as content_router  # noqa: E402
from app.api.v1 import health as health_router  # noqa: E402
from app.api.v1 import integrations as integrations_router  # noqa: E402
from app.api.v1 import knowledge as knowledge_router  # noqa: E402
from app.api.v1 import products as products_router  # noqa: E402
from app.api.v1 import social_accounts as social_accounts_router  # noqa: E402
from app.api.v1 import sse as sse_router  # noqa: E402
from app.api.v1 import team as team_router  # noqa: E402
from app.api.v1 import webhooks as webhooks_router  # noqa: E402
from app.services.ai_engine import handle_inbound_message_stored  # noqa: E402
from app.services.events import subscribe_domain_event  # noqa: E402

subscribe_domain_event("inbound_message_stored", handle_inbound_message_stored)

app.include_router(health_router.router)
app.include_router(auth_router.router, prefix="/api/v1/auth", tags=["Authentication"])
app.include_router(business_router.router, prefix="/api/v1/businesses", tags=["Businesses"])
app.include_router(team_router.router, prefix="/api/v1/team", tags=["Team"])
app.include_router(integrations_router.router, prefix="/api/v1/integrations", tags=["Integrations"])
app.include_router(social_accounts_router.router, prefix="/api/v1/social-accounts", tags=["Social Accounts"])
app.include_router(webhooks_router.router, prefix="/api/v1/webhooks", tags=["Webhooks"])
app.include_router(conversations_router.router, prefix="/api/v1/conversations", tags=["Unified Inbox"])
app.include_router(sse_router.router, prefix="/api/v1/sse", tags=["Realtime SSE"])
app.include_router(knowledge_router.router, prefix="/api/v1/knowledge", tags=["Knowledge Base"])
app.include_router(products_router.router, prefix="/api/v1/products", tags=["Product Catalog"])
app.include_router(ai_router.router, prefix="/api/v1/ai", tags=["AI Assistant"])
app.include_router(content_router.router, prefix="/api/v1/content", tags=["Content Studio"])
app.include_router(crm_router.router, prefix="/api/v1", tags=["CRM"])
app.include_router(analytics_router.router, prefix="/api/v1/analytics", tags=["Analytics"])
app.include_router(billing_router.router, prefix="/api/v1/billing", tags=["Billing"])
app.include_router(onboarding_router.router, prefix="/api/v1/onboarding", tags=["Onboarding"])
app.include_router(admin_router.router, prefix="/api/v1/admin", tags=["Platform Admin"])
