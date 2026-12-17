"""PostgreSQL Row Level Security (RLS) integration tests.

Requires TEST_DATABASE_URL pointing to a migrated PostgreSQL database
(e.g. postgresql+asyncpg://socialpilot:socialpilot_dev@localhost:5432/socialpilot).
Skipped automatically when TEST_DATABASE_URL is not configured.
"""

import os
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

TEST_PG_URL = os.environ.get("TEST_DATABASE_URL")


@pytest.mark.asyncio
@pytest.mark.skipif(not TEST_PG_URL, reason="TEST_DATABASE_URL (PostgreSQL) not configured")
async def test_postgres_rls_enforces_tenant_isolation():
    """Verify PostgreSQL RLS blocks reading/writing another tenant's rows even via raw SQL."""
    engine = create_async_engine(TEST_PG_URL)  # type: ignore[arg-type]
    biz_a = str(uuid4())
    biz_b = str(uuid4())

    async with engine.begin() as conn:
        await conn.execute(text("SELECT set_config('app.bypass_rls', 'on', true)"))
        await conn.execute(
            text("INSERT INTO businesses (id, name, slug) VALUES (:id, :name, :slug)"),
            {"id": biz_a, "name": "RLS Biz A", "slug": f"rls-a-{biz_a[:8]}"},
        )
        await conn.execute(
            text("INSERT INTO businesses (id, name, slug) VALUES (:id, :name, :slug)"),
            {"id": biz_b, "name": "RLS Biz B", "slug": f"rls-b-{biz_b[:8]}"},
        )
        await conn.execute(
            text("INSERT INTO ai_settings (id, business_id) VALUES (:id, :bid)"),
            {"id": str(uuid4()), "bid": biz_a},
        )
        await conn.execute(
            text("INSERT INTO ai_settings (id, business_id) VALUES (:id, :bid)"),
            {"id": str(uuid4()), "bid": biz_b},
        )

    try:
        # Query scoped strictly to Business A (bypass_rls off)
        async with engine.begin() as conn:
            await conn.execute(text("SELECT set_config('app.bypass_rls', 'off', true)"))
            await conn.execute(
                text("SELECT set_config('app.current_business_id', :bid, true)"),
                {"bid": biz_a},
            )
            rows = (
                await conn.execute(
                    text("SELECT business_id::text FROM ai_settings WHERE business_id IN (:a, :b)"),
                    {"a": biz_a, "b": biz_b},
                )
            ).scalars().all()
            assert rows == [biz_a]

            # Attempting to UPDATE Business B's row affects 0 rows
            upd = await conn.execute(
                text("UPDATE ai_settings SET brand_voice = 'hacked' WHERE business_id = :b"),
                {"b": biz_b},
            )
            assert upd.rowcount == 0
    finally:
        async with engine.begin() as conn:
            await conn.execute(text("SELECT set_config('app.bypass_rls', 'on', true)"))
            await conn.execute(
                text("DELETE FROM businesses WHERE id IN (:a, :b)"),
                {"a": biz_a, "b": biz_b},
            )
        await engine.dispose()
