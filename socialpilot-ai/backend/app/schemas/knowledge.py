"""Pydantic schemas for Knowledge Base documents, chunks, products, and policies."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field


class KnowledgeTextCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=500)
    source_type: str = Field(default="text", pattern="^(manual|faq|text)$")
    content: str = Field(..., min_length=1, max_length=200000)


class KnowledgeChunkResponse(BaseModel):
    id: UUID
    document_id: UUID
    chunk_index: int
    content: str
    token_count: int | None
    metadata: dict[str, Any] | None = None
    created_at: datetime


class KnowledgeDocumentResponse(BaseModel):
    id: UUID
    business_id: UUID
    title: str
    source_type: str
    mime_type: str | None
    status: str
    error: str | None
    version: int
    embedding_model: str | None
    embedding_dimension: int | None
    chunk_count: int = 0
    created_at: datetime
    updated_at: datetime
    chunks: list[KnowledgeChunkResponse] | None = None


class KnowledgeDocumentListResponse(BaseModel):
    items: list[KnowledgeDocumentResponse]
    total: int


class KnowledgeTestRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=1000)
    top_k: int = Field(default=5, ge=1, le=20)


class RetrievedSourceItem(BaseModel):
    chunk_id: UUID
    document_id: UUID
    document_title: str
    page: int | None = None
    heading: str | None = None
    content: str
    score: float


class KnowledgeTestResponse(BaseModel):
    has_relevant_knowledge: bool
    message: str | None = None
    sources: list[RetrievedSourceItem]
    matched_products: list[dict[str, Any]] = Field(default_factory=list)


# --- Products ---


class ProductCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=500)
    description: str | None = None
    category: str | None = Field(None, max_length=100)
    sku: str | None = Field(None, max_length=100)
    price: float | None = Field(None, ge=0)
    currency: str = Field(default="NPR", max_length=10)
    availability_status: str = Field(
        default="in_stock", pattern="^(in_stock|out_of_stock|preorder|discontinued)$"
    )
    stock_quantity: int | None = Field(None, ge=0)
    attributes: dict[str, Any] | None = None
    is_active: bool = True


class ProductUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=500)
    description: str | None = None
    category: str | None = Field(None, max_length=100)
    sku: str | None = Field(None, max_length=100)
    price: float | None = Field(None, ge=0)
    currency: str | None = Field(None, max_length=10)
    availability_status: str | None = Field(
        None, pattern="^(in_stock|out_of_stock|preorder|discontinued)$"
    )
    stock_quantity: int | None = Field(None, ge=0)
    attributes: dict[str, Any] | None = None
    is_active: bool | None = None


class ProductResponse(BaseModel):
    id: UUID
    business_id: UUID
    name: str
    description: str | None
    category: str | None
    sku: str | None
    price: float | None
    currency: str
    availability_status: str
    stock_quantity: int | None
    attributes: dict[str, Any] | None
    is_active: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ProductListResponse(BaseModel):
    items: list[ProductResponse]
    total: int


class ProductCSVPreviewResponse(BaseModel):
    headers: list[str]
    sample_rows: list[dict[str, str]]
    total_rows: int
    suggested_mapping: dict[str, str | None]


class ProductCSVImportRequest(BaseModel):
    csv_content: str = Field(..., min_length=1)
    column_mapping: dict[str, str | None]


# --- Business Policies ---


class BusinessPolicyUpdate(BaseModel):
    delivery_policy: str | None = None
    delivery_charges: dict[str, Any] | None = None
    return_policy: str | None = None
    payment_methods: list[str] | dict[str, Any] | None = None
    contact_info: dict[str, Any] | None = None
    hours_exceptions: list[dict[str, Any]] | dict[str, Any] | None = None
    discount_rules: dict[str, Any] | None = None


class BusinessPolicyResponse(BaseModel):
    id: UUID
    business_id: UUID
    delivery_policy: str | None
    delivery_charges: dict[str, Any] | None
    return_policy: str | None
    payment_methods: list[str] | dict[str, Any] | None
    contact_info: dict[str, Any] | None
    hours_exceptions: list[dict[str, Any]] | dict[str, Any] | None
    discount_rules: dict[str, Any] | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
