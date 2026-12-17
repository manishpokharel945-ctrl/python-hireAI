"""Server-persisted onboarding progress."""

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import TenantContext, require_permission
from app.models.domain import OnboardingProgress

router = APIRouter()


class OnboardingUpdate(BaseModel):
    current_step: int = Field(..., ge=1, le=10)
    completed_steps: list[int] = Field(default_factory=list)
    skipped_steps: list[int] = Field(default_factory=list)
    data: dict = Field(default_factory=dict)
    completed: bool = False


@router.get("")
async def get_progress(
    ctx: Annotated[TenantContext, Depends(require_permission("business.view"))],
    db: AsyncSession = Depends(get_db),
):
    row = (await db.execute(
        select(OnboardingProgress).where(OnboardingProgress.business_id == ctx.business_id)
    )).scalar_one_or_none()
    if not row:
        return {"current_step": 1, "completed_steps": [], "skipped_steps": [], "data": {}, "completed_at": None}
    return {
        "current_step": row.current_step,
        "completed_steps": row.completed_steps or [],
        "skipped_steps": row.skipped_steps or [],
        "data": row.data or {},
        "completed_at": row.completed_at,
    }


@router.put("")
async def update_progress(
    body: OnboardingUpdate,
    ctx: Annotated[TenantContext, Depends(require_permission("business.edit"))],
    db: AsyncSession = Depends(get_db),
):
    row = (await db.execute(
        select(OnboardingProgress).where(OnboardingProgress.business_id == ctx.business_id)
    )).scalar_one_or_none()
    if not row:
        row = OnboardingProgress(business_id=ctx.business_id)
        db.add(row)
    row.current_step = body.current_step
    row.completed_steps = body.completed_steps
    row.skipped_steps = body.skipped_steps
    row.data = body.data
    if body.completed:
        from datetime import datetime, timezone
        row.completed_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(row)
    return {
        "current_step": row.current_step,
        "completed_steps": row.completed_steps or [],
        "skipped_steps": row.skipped_steps or [],
        "data": row.data or {},
        "completed_at": row.completed_at,
    }
