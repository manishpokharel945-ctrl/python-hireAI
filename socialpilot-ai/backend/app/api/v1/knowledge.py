"""Knowledge Base & Structured Policies API router."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import TenantContext, require_permission
from app.schemas.auth import MessageResponse
from app.schemas.knowledge import (
    BusinessPolicyResponse,
    BusinessPolicyUpdate,
    KnowledgeDocumentListResponse,
    KnowledgeDocumentResponse,
    KnowledgeTestRequest,
    KnowledgeTestResponse,
    KnowledgeTextCreate,
)
from app.services.knowledge import (
    BusinessPolicyService,
    KnowledgeRetriever,
    KnowledgeService,
)

router = APIRouter()


@router.post("/documents", response_model=KnowledgeDocumentResponse, status_code=201)
async def create_document(
    ctx: Annotated[TenantContext, Depends(require_permission("knowledge.manage"))],
    db: AsyncSession = Depends(get_db),
    file: UploadFile | None = File(None),
    title: str | None = Form(None),
    source_type: str = Form("text"),
    content: str | None = Form(None),
):
    """Upload a document file (PDF, DOCX, TXT, MD, CSV) or submit text/FAQ."""
    svc = KnowledgeService(db, ctx)
    if file is not None:
        raw = await file.read()
        return await svc.create_file_document(
            file.filename or "upload.txt",
            raw,
            declared_mime=file.content_type,
            title=title,
        )
    if not content:
        from app.core.exceptions import ValidationError
        raise ValidationError("Either 'file' or 'content' must be provided")
    return await svc.create_text_document(
        title=title or "Untitled Knowledge",
        content=content,
        source_type=source_type,
    )


@router.post("/documents/text", response_model=KnowledgeDocumentResponse, status_code=201)
async def create_text_document_json(
    body: KnowledgeTextCreate,
    ctx: Annotated[TenantContext, Depends(require_permission("knowledge.manage"))],
    db: AsyncSession = Depends(get_db),
):
    """JSON endpoint to submit manual text or FAQ knowledge."""
    svc = KnowledgeService(db, ctx)
    return await svc.create_text_document(
        title=body.title, content=body.content, source_type=body.source_type
    )


@router.get("/documents", response_model=KnowledgeDocumentListResponse)
async def list_documents(
    ctx: Annotated[TenantContext, Depends(require_permission("knowledge.view"))],
    q: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
):
    svc = KnowledgeService(db, ctx)
    items = await svc.list_documents(q=q)
    return KnowledgeDocumentListResponse(items=items, total=len(items))


@router.get("/documents/{document_id}", response_model=KnowledgeDocumentResponse)
async def get_document(
    document_id: UUID,
    ctx: Annotated[TenantContext, Depends(require_permission("knowledge.view"))],
    db: AsyncSession = Depends(get_db),
):
    svc = KnowledgeService(db, ctx)
    return await svc.get_document(document_id)


@router.patch("/documents/{document_id}", response_model=KnowledgeDocumentResponse)
async def update_document(
    document_id: UUID,
    body: KnowledgeTextCreate,
    ctx: Annotated[TenantContext, Depends(require_permission("knowledge.manage"))],
    db: AsyncSession = Depends(get_db),
):
    svc = KnowledgeService(db, ctx)
    return await svc.update_text_document(
        document_id, title=body.title, content=body.content
    )


@router.delete("/documents/{document_id}", response_model=MessageResponse)
async def delete_document(
    document_id: UUID,
    ctx: Annotated[TenantContext, Depends(require_permission("knowledge.manage"))],
    db: AsyncSession = Depends(get_db),
):
    svc = KnowledgeService(db, ctx)
    await svc.delete_document(document_id)
    return MessageResponse(message="Knowledge document deleted")


@router.post("/documents/re-embed")
async def reembed_documents(
    ctx: Annotated[TenantContext, Depends(require_permission("knowledge.manage"))],
    db: AsyncSession = Depends(get_db),
):
    svc = KnowledgeService(db, ctx)
    count = await svc.reembed_all_documents()
    return {"queued_documents": count}


@router.post("/test", response_model=KnowledgeTestResponse)
async def test_knowledge_retrieval(
    body: KnowledgeTestRequest,
    ctx: Annotated[TenantContext, Depends(require_permission("knowledge.view"))],
    db: AsyncSession = Depends(get_db),
):
    """Test hybrid retrieval and product lookup without generating an AI reply."""
    retriever = KnowledgeRetriever(db, ctx)
    return await retriever.retrieve(body.query, top_k=body.top_k)


@router.get("/policies", response_model=BusinessPolicyResponse)
async def get_business_policies(
    ctx: Annotated[TenantContext, Depends(require_permission("knowledge.view"))],
    db: AsyncSession = Depends(get_db),
):
    return await BusinessPolicyService(db, ctx).get_or_create()


@router.put("/policies", response_model=BusinessPolicyResponse)
async def update_business_policies(
    body: BusinessPolicyUpdate,
    ctx: Annotated[TenantContext, Depends(require_permission("knowledge.manage"))],
    db: AsyncSession = Depends(get_db),
):
    return await BusinessPolicyService(db, ctx).update(body)
