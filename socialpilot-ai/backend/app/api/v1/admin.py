"""Strictly role-guarded platform administration APIs."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import CurrentUser, require_platform_admin
from app.models.business import Business
from app.models.domain import AIRun, Subscription, UsageRecord
from app.models.user import User

router = APIRouter()


class UserStatusUpdate(BaseModel):
    is_active: bool


@router.get("/overview")
async def overview(
    admin: Annotated[CurrentUser, Depends(require_platform_admin)],
    db: AsyncSession = Depends(get_db),
):
    businesses = (await db.execute(select(func.count(Business.id)).where(Business.deleted_at.is_(None)))).scalar_one()
    users = (await db.execute(select(func.count(User.id)))).scalar_one()
    active_subscriptions = (await db.execute(
        select(func.count(Subscription.id)).where(Subscription.status.in_(["active", "trialing"]))
    )).scalar_one()
    ai_runs = (await db.execute(select(func.count(AIRun.id)))).scalar_one()
    return {
        "businesses": businesses,
        "users": users,
        "active_subscriptions": active_subscriptions,
        "ai_runs": ai_runs,
        "admin_id": str(admin.id),
        "privacy_boundary": "No customer message bodies or knowledge document contents are exposed.",
    }


@router.get("/users")
async def users(
    admin: Annotated[CurrentUser, Depends(require_platform_admin)],
    q: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(User).order_by(User.created_at.desc()).limit(200)
    if q:
        stmt = stmt.where(User.email.ilike(f"%{q}%"))
    rows = list((await db.execute(stmt)).scalars().all())
    return {"items": [
        {
            "id": str(row.id),
            "email": row.email,
            "full_name": row.full_name,
            "is_active": row.is_active,
            "is_platform_admin": row.is_platform_admin,
            "email_verified": row.email_verified_at is not None,
            "created_at": row.created_at,
            "last_login_at": row.last_login_at,
        }
        for row in rows
    ]}


@router.patch("/users/{user_id}")
async def update_user(
    user_id: str,
    body: UserStatusUpdate,
    admin: Annotated[CurrentUser, Depends(require_platform_admin)],
    db: AsyncSession = Depends(get_db),
):
    from uuid import UUID
    row = (await db.execute(select(User).where(User.id == UUID(user_id)))).scalar_one_or_none()
    if not row:
        from app.core.exceptions import NotFoundError
        raise NotFoundError("User", user_id)
    row.is_active = body.is_active
    await db.commit()
    return {"id": str(row.id), "is_active": row.is_active}


@router.get("/usage")
async def aggregate_usage(
    admin: Annotated[CurrentUser, Depends(require_platform_admin)],
    db: AsyncSession = Depends(get_db),
):
    rows = (await db.execute(
        select(UsageRecord.metric, func.sum(UsageRecord.count))
        .group_by(UsageRecord.metric)
    )).all()
    return {"items": [{"metric": metric, "count": int(count)} for metric, count in rows]}
