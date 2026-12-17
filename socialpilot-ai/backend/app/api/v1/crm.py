from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import TenantContext, require_permission
from app.schemas.auth import MessageResponse
from app.schemas.crm import (
    CustomerListResponse,
    CustomerMergeRequest,
    CustomerNoteCreate,
    CustomerNoteResponse,
    CustomerResponse,
    CustomerUpdate,
    LeadConvertRequest,
    LeadCreate,
    LeadListResponse,
    LeadLostRequest,
    LeadResponse,
    LeadSuggestionRequest,
    LeadUpdate,
)
from app.services.crm import CRMService

router = APIRouter()


@router.get("/customers", response_model=CustomerListResponse)
async def list_customers(
    ctx: Annotated[TenantContext, Depends(require_permission("customers.view"))],
    q: str | None = Query(None),
    platform: str | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
):
    items, total = await CRMService(db, ctx).list_customers(q, platform, limit, offset)
    return CustomerListResponse(items=items, total=total)


@router.get("/customers/{customer_id}", response_model=CustomerResponse)
async def get_customer(
    customer_id: UUID,
    ctx: Annotated[TenantContext, Depends(require_permission("customers.view"))],
    db: AsyncSession = Depends(get_db),
):
    return await CRMService(db, ctx).get_customer(customer_id)


@router.patch("/customers/{customer_id}", response_model=CustomerResponse)
async def update_customer(
    customer_id: UUID,
    body: CustomerUpdate,
    ctx: Annotated[TenantContext, Depends(require_permission("customers.edit"))],
    db: AsyncSession = Depends(get_db),
):
    return await CRMService(db, ctx).update_customer(customer_id, body)


@router.post("/customers/{customer_id}/notes", response_model=CustomerNoteResponse)
async def add_customer_note(
    customer_id: UUID,
    body: CustomerNoteCreate,
    ctx: Annotated[TenantContext, Depends(require_permission("customers.edit"))],
    db: AsyncSession = Depends(get_db),
):
    return await CRMService(db, ctx).add_note(customer_id, body)


@router.post("/customers/merge", response_model=CustomerResponse)
async def merge_customers(
    body: CustomerMergeRequest,
    ctx: Annotated[TenantContext, Depends(require_permission("customers.edit"))],
    db: AsyncSession = Depends(get_db),
):
    return await CRMService(db, ctx).merge_customers(body)


@router.post("/customers/{customer_id}/export")
async def export_customer(
    customer_id: UUID,
    ctx: Annotated[TenantContext, Depends(require_permission("customers.view"))],
    db: AsyncSession = Depends(get_db),
):
    return await CRMService(db, ctx).export_customer(customer_id)


@router.delete("/customers/{customer_id}", response_model=MessageResponse)
async def anonymize_customer(
    customer_id: UUID,
    ctx: Annotated[TenantContext, Depends(require_permission("customers.edit"))],
    db: AsyncSession = Depends(get_db),
):
    await CRMService(db, ctx).anonymize_customer(customer_id)
    return MessageResponse(message="Customer anonymised")


@router.get("/leads", response_model=LeadListResponse)
async def list_leads(
    ctx: Annotated[TenantContext, Depends(require_permission("customers.view"))],
    status: str | None = Query(None),
    assigned_to: UUID | None = Query(None),
    db: AsyncSession = Depends(get_db),
):
    items, total = await CRMService(db, ctx).list_leads(status, assigned_to)
    return LeadListResponse(items=items, total=total)


@router.post("/leads", response_model=LeadResponse, status_code=201)
async def create_lead(
    body: LeadCreate,
    ctx: Annotated[TenantContext, Depends(require_permission("customers.edit"))],
    db: AsyncSession = Depends(get_db),
):
    return await CRMService(db, ctx).create_lead(body)


@router.get("/leads/{lead_id}", response_model=LeadResponse)
async def get_lead(
    lead_id: UUID,
    ctx: Annotated[TenantContext, Depends(require_permission("customers.view"))],
    db: AsyncSession = Depends(get_db),
):
    return await CRMService(db, ctx).get_lead(lead_id)


@router.patch("/leads/{lead_id}", response_model=LeadResponse)
async def update_lead(
    lead_id: UUID,
    body: LeadUpdate,
    ctx: Annotated[TenantContext, Depends(require_permission("customers.edit"))],
    db: AsyncSession = Depends(get_db),
):
    return await CRMService(db, ctx).update_lead(lead_id, body)


@router.post("/leads/{lead_id}/convert", response_model=LeadResponse)
async def convert_lead(
    lead_id: UUID,
    body: LeadConvertRequest,
    ctx: Annotated[TenantContext, Depends(require_permission("customers.edit"))],
    db: AsyncSession = Depends(get_db),
):
    return await CRMService(db, ctx).convert_lead(lead_id, body)


@router.post("/leads/{lead_id}/lost", response_model=LeadResponse)
async def lose_lead(
    lead_id: UUID,
    body: LeadLostRequest,
    ctx: Annotated[TenantContext, Depends(require_permission("customers.edit"))],
    db: AsyncSession = Depends(get_db),
):
    return await CRMService(db, ctx).lose_lead(lead_id, body)


@router.post("/leads/suggestions", response_model=LeadResponse, status_code=201)
async def suggest_lead(
    body: LeadSuggestionRequest,
    ctx: Annotated[TenantContext, Depends(require_permission("customers.edit"))],
    db: AsyncSession = Depends(get_db),
):
    return await CRMService(db, ctx).suggest_lead(body)


@router.post("/leads/{lead_id}/confirm", response_model=LeadResponse)
async def confirm_lead(
    lead_id: UUID,
    ctx: Annotated[TenantContext, Depends(require_permission("customers.edit"))],
    db: AsyncSession = Depends(get_db),
):
    return await CRMService(db, ctx).confirm_suggestion(lead_id)


@router.post("/leads/{lead_id}/dismiss", response_model=LeadResponse)
async def dismiss_lead(
    lead_id: UUID,
    ctx: Annotated[TenantContext, Depends(require_permission("customers.edit"))],
    db: AsyncSession = Depends(get_db),
):
    return await CRMService(db, ctx).dismiss_suggestion(lead_id)
