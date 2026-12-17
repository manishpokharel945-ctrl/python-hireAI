"""Product catalog & CSV import API router."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import TenantContext, require_permission
from app.schemas.auth import MessageResponse
from app.schemas.knowledge import (
    ProductCSVImportRequest,
    ProductCSVPreviewResponse,
    ProductCreate,
    ProductListResponse,
    ProductResponse,
    ProductUpdate,
)
from app.services.knowledge import ProductService

router = APIRouter()


class CSVPreviewInput(BaseModel):
    csv_content: str


@router.get("", response_model=ProductListResponse)
async def list_products(
    ctx: Annotated[TenantContext, Depends(require_permission("products.view"))],
    q: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
):
    items = await ProductService(db, ctx).list_products(q=q)
    return ProductListResponse(items=items, total=len(items))


@router.post("", response_model=ProductResponse, status_code=201)
async def create_product(
    body: ProductCreate,
    ctx: Annotated[TenantContext, Depends(require_permission("products.manage"))],
    db: AsyncSession = Depends(get_db),
):
    return await ProductService(db, ctx).create_product(body)


@router.patch("/{product_id}", response_model=ProductResponse)
async def update_product(
    product_id: UUID,
    body: ProductUpdate,
    ctx: Annotated[TenantContext, Depends(require_permission("products.manage"))],
    db: AsyncSession = Depends(get_db),
):
    return await ProductService(db, ctx).update_product(product_id, body)


@router.delete("/{product_id}", response_model=MessageResponse)
async def delete_product(
    product_id: UUID,
    ctx: Annotated[TenantContext, Depends(require_permission("products.manage"))],
    db: AsyncSession = Depends(get_db),
):
    await ProductService(db, ctx).delete_product(product_id)
    return MessageResponse(message="Product deleted")


@router.post("/csv/preview", response_model=ProductCSVPreviewResponse)
async def preview_csv_import(
    body: CSVPreviewInput,
    ctx: Annotated[TenantContext, Depends(require_permission("products.manage"))],
    db: AsyncSession = Depends(get_db),
):
    return ProductService(db, ctx).preview_csv(body.csv_content)


@router.post("/csv/import", response_model=ProductListResponse, status_code=201)
async def import_csv_products(
    body: ProductCSVImportRequest,
    ctx: Annotated[TenantContext, Depends(require_permission("products.manage"))],
    db: AsyncSession = Depends(get_db),
):
    items = await ProductService(db, ctx).import_csv(body.csv_content, body.column_mapping)
    return ProductListResponse(items=items, total=len(items))
