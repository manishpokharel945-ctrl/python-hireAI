"""Subscription, plan, usage, and payment-provider status APIs."""

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import TenantContext, require_permission
from app.core.exceptions import PaymentNotConfiguredError, ValidationError
from app.integrations.payment.base import get_payment_provider
from app.models.domain import Invoice, Subscription, SubscriptionPlan, UsageRecord

router = APIRouter()


class CheckoutRequest(BaseModel):
    plan_code: str = Field(..., min_length=1, max_length=50)
    success_url: str = Field(..., min_length=1, max_length=2000)
    cancel_url: str = Field(..., min_length=1, max_length=2000)


@router.get("/subscription")
async def subscription(
    ctx: Annotated[TenantContext, Depends(require_permission("billing.view"))],
    db: AsyncSession = Depends(get_db),
):
    row = (await db.execute(
        select(Subscription).where(Subscription.business_id == ctx.business_id)
        .order_by(Subscription.updated_at.desc()).limit(1)
    )).scalar_one_or_none()
    if not row:
        return {"status": "none", "plan": None, "cancel_at_period_end": False}
    plan = (await db.execute(select(SubscriptionPlan).where(SubscriptionPlan.id == row.plan_id))).scalar_one_or_none()
    return {
        "status": row.status,
        "plan": {
            "id": str(plan.id) if plan else None,
            "code": plan.code if plan else None,
            "name": plan.name if plan else None,
            "price_amount": float(plan.price_amount) if plan else None,
            "currency": plan.currency if plan else "NPR",
            "entitlements": plan.entitlements if plan else {},
        } if plan else None,
        "current_period_start": row.current_period_start,
        "current_period_end": row.current_period_end,
        "cancel_at_period_end": row.cancel_at_period_end,
        "payment_provider": row.payment_provider,
    }


@router.get("/plans")
async def plans(
    db: AsyncSession = Depends(get_db),
):
    rows = list((await db.execute(
        select(SubscriptionPlan).where(SubscriptionPlan.is_active.is_(True))
        .order_by(SubscriptionPlan.sort_order)
    )).scalars().all())
    return {"items": [
        {
            "id": str(row.id),
            "code": row.code,
            "name": row.name,
            "price_amount": float(row.price_amount),
            "currency": row.currency,
            "billing_interval": row.billing_interval,
            "entitlements": row.entitlements,
        }
        for row in rows
    ]}


@router.post("/checkout")
async def checkout(
    body: CheckoutRequest,
    ctx: Annotated[TenantContext, Depends(require_permission("billing.manage"))],
):
    plan = body.plan_code
    provider = get_payment_provider()
    try:
        result = await provider.create_checkout_session(
            business_id=ctx.business_id,
            plan_code=plan,
            success_url=body.success_url,
            cancel_url=body.cancel_url,
        )
        return {"checkout_url": result.checkout_url, "provider_session_id": result.provider_session_id}
    except PaymentNotConfiguredError as exc:
        raise exc


@router.post("/cancel")
async def cancel_subscription(
    ctx: Annotated[TenantContext, Depends(require_permission("billing.manage"))],
    db: AsyncSession = Depends(get_db),
):
    row = (await db.execute(
        select(Subscription).where(Subscription.business_id == ctx.business_id)
        .order_by(Subscription.updated_at.desc()).limit(1)
    )).scalar_one_or_none()
    if not row:
        raise ValidationError("No subscription exists for this workspace")
    row.cancel_at_period_end = True
    await db.commit()
    return {"status": "cancel_scheduled", "cancel_at_period_end": True}


@router.get("/invoices")
async def invoices(
    ctx: Annotated[TenantContext, Depends(require_permission("billing.view"))],
    db: AsyncSession = Depends(get_db),
):
    rows = list((await db.execute(
        select(Invoice).where(Invoice.business_id == ctx.business_id)
        .order_by(Invoice.created_at.desc())
    )).scalars().all())
    return {"items": [
        {
            "id": str(row.id),
            "invoice_number": row.invoice_number,
            "amount": float(row.amount),
            "currency": row.currency,
            "status": row.status,
            "provider": row.provider,
            "paid_at": row.paid_at,
            "created_at": row.created_at,
        }
        for row in rows
    ]}


@router.get("/usage")
async def usage(
    ctx: Annotated[TenantContext, Depends(require_permission("billing.view"))],
    db: AsyncSession = Depends(get_db),
):
    rows = list((await db.execute(
        select(UsageRecord).where(UsageRecord.business_id == ctx.business_id)
        .order_by(UsageRecord.period_start.desc(), UsageRecord.metric)
    )).scalars().all())
    return {"items": [
        {
            "metric": row.metric,
            "count": row.count,
            "limit": row.limit_value,
            "period_start": row.period_start,
            "period_end": row.period_end,
            "percentage": round(row.count / row.limit_value * 100, 1) if row.limit_value else None,
            "warning": "limit" if row.limit_value and row.count >= row.limit_value
            else "warning" if row.limit_value and row.count / row.limit_value >= 0.8
            else "ok",
        }
        for row in rows
    ]}
