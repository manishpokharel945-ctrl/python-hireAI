"""pytest configuration and shared async fixtures."""

import os
import sys
from collections.abc import AsyncGenerator

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

# Add backend to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

os.environ["SECRET_KEY"] = "test-secret-key-must-be-at-least-32-chars-long"
os.environ["JWT_SECRET_KEY"] = "test-jwt-secret-key-must-be-at-least-32-chars-long"
os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///:memory:"
os.environ["DATABASE_URL_SYNC"] = "sqlite:///:memory:"
os.environ["REDIS_URL"] = os.environ.get("TEST_REDIS_URL", "memory://")
os.environ["CELERY_BROKER_URL"] = "memory://"
os.environ["CELERY_RESULT_BACKEND"] = "memory://"
os.environ["APP_ENV"] = "development"
os.environ["EMAIL_BACKEND"] = "console"
os.environ["RATE_LIMIT_AUTH_PER_MINUTE"] = "100"  # Raised for normal API tests; rate limit test uses explicit limit

from app.core.database import Base, get_db  # noqa: E402
from app.core.security import _memory_lockouts, _memory_login_failures  # noqa: E402
from app.main import app  # noqa: E402
from app.models.domain import SubscriptionPlan  # noqa: E402


@pytest_asyncio.fixture
async def db_engine():
    """Create a fresh in-memory SQLite async engine for each test."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()


@pytest_asyncio.fixture
async def db_session(db_engine) -> AsyncGenerator[AsyncSession, None]:
    """Yield an async session bound to the test engine and seed plans."""
    session_factory = async_sessionmaker(
        db_engine, class_=AsyncSession, expire_on_commit=False
    )
    async with session_factory() as session:
        # Seed default subscription plans
        plans = [
            SubscriptionPlan(
                code="starter",
                name="Starter",
                price_amount=999.00,
                currency="NPR",
                billing_interval="monthly",
                sort_order=1,
                entitlements={
                    "max_social_accounts": 2,
                    "max_staff_members": 0,
                    "max_workspaces": 1,
                    "monthly_ai_replies": 50,
                    "monthly_content_generations": 10,
                    "features": ["basic_inbox", "basic_analytics"],
                },
            ),
            SubscriptionPlan(
                code="growth",
                name="Growth",
                price_amount=1999.00,
                currency="NPR",
                billing_interval="monthly",
                sort_order=2,
                entitlements={
                    "max_social_accounts": 5,
                    "max_staff_members": 3,
                    "max_workspaces": 2,
                    "monthly_ai_replies": 200,
                    "monthly_content_generations": 50,
                    "features": ["basic_inbox", "advanced_inbox", "content_scheduling"],
                },
            ),
            SubscriptionPlan(
                code="professional",
                name="Professional",
                price_amount=3999.00,
                currency="NPR",
                billing_interval="monthly",
                sort_order=3,
                entitlements={
                    "max_social_accounts": 15,
                    "max_staff_members": 10,
                    "max_workspaces": 5,
                    "monthly_ai_replies": 1000,
                    "monthly_content_generations": 200,
                    "features": ["basic_inbox", "advanced_inbox", "automation", "team_access"],
                },
            ),
        ]
        session.add_all(plans)
        await session.commit()
        yield session


@pytest_asyncio.fixture
async def client(db_session: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    """HTTPX AsyncClient wired to FastAPI with overridden DB dependency."""
    _memory_login_failures.clear()
    _memory_lockouts.clear()

    async def _override_get_db() -> AsyncGenerator[AsyncSession, None]:
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac
    app.dependency_overrides.clear()
