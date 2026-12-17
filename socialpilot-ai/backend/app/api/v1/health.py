"""Health and readiness endpoints."""

from fastapi import APIRouter
from sqlalchemy import text

from app.core.database import async_session_factory

router = APIRouter()


@router.get("/health")
async def health():
    """Liveness check — always returns OK if the process is running."""
    return {"status": "healthy"}


@router.get("/ready")
async def ready():
    """Readiness check — verifies database and Redis connectivity."""
    checks = {}

    # Database check
    try:
        async with async_session_factory() as session:
            await session.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except Exception as e:
        checks["database"] = f"error: {str(e)}"

    # Redis check
    try:
        import redis.asyncio as aioredis
        from app.core.config import get_settings
        settings = get_settings()
        r = aioredis.from_url(settings.redis_url)
        await r.ping()
        await r.aclose()
        checks["redis"] = "ok"
    except Exception as e:
        checks["redis"] = f"error: {str(e)}"

    all_ok = all(v == "ok" for v in checks.values())

    if not all_ok:
        from fastapi.responses import JSONResponse
        return JSONResponse(
            status_code=503,
            content={"status": "not_ready", "checks": checks},
        )

    return {"status": "ready", "checks": checks}
