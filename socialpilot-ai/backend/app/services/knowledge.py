"""Knowledge Base, Product Catalog, Structured Policies, and Hybrid Retrieval."""

import csv
import hashlib
import io
import math
import re
import uuid
from typing import Any
from uuid import UUID

import structlog
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.llm import LLMClient
from app.core.dependencies import TenantContext
from app.core.exceptions import NotFoundError, ValidationError
from app.integrations.storage.base import get_storage_backend
from app.models.domain import (
    BusinessPolicy,
    KnowledgeChunk,
    KnowledgeDocument,
    Product,
)
from app.repositories import (
    BusinessPolicyRepository,
    KnowledgeChunkRepository,
    KnowledgeDocumentRepository,
    ProductRepository,
)
from app.schemas.knowledge import (
    BusinessPolicyUpdate,
    ProductCreate,
    ProductUpdate,
)
from app.services.audit import AuditService
from app.services.knowledge_pipeline import sanitize_filename, validate_upload

logger = structlog.get_logger(__name__)

# Common romanized Nepali -> English/Devanagari product & policy synonyms for lookup
ROMAN_NEPALI_SYNONYMS: dict[str, list[str]] = {
    "jutta": ["shoes", "shoe", "जुत्ता"],
    "kapada": ["clothes", "dress", "कपडा", "kurta"],
    "saree": ["sari", "साडी"],
    "kurti": ["kurta", "कुर्ती"],
    "jacket": ["coat", "ज्याकेट"],
    "jhola": ["bag", "झोला"],
    "chasma": ["glasses", "sunglasses", "चस्मा"],
    "ghadi": ["watch", "घडी"],
    "saman": ["product", "item"],
    "khana": ["food", "meal", "खाना"],
    "momo": ["मोमो", "dumpling"],
    "chiya": ["tea", "चिया"],
    "coffee": ["कफी"],
}


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


def _enqueue_kb_task(business_id: UUID, document_id: UUID) -> None:
    try:
        from app.workers.tasks import process_knowledge_document
        process_knowledge_document.delay(str(business_id), str(document_id))
    except Exception as exc:
        logger.warning("kb_celery_dispatch_skipped", error=str(exc), document_id=str(document_id))


class KnowledgeService:
    """Manages knowledge documents and re-embedding."""

    def __init__(self, db: AsyncSession, ctx: TenantContext):
        self.db = db
        self.ctx = ctx
        self.doc_repo = KnowledgeDocumentRepository(db, ctx)
        self.chunk_repo = KnowledgeChunkRepository(db, ctx)
        self.audit = AuditService(db)

    async def _serialize_doc(
        self, doc: KnowledgeDocument, include_chunks: bool = False
    ) -> dict[str, Any]:
        chunk_count = (
            await self.db.execute(
                select(func.count(KnowledgeChunk.id)).where(
                    KnowledgeChunk.business_id == self.ctx.business_id,
                    KnowledgeChunk.document_id == doc.id,
                )
            )
        ).scalar_one()

        chunks_out = None
        if include_chunks:
            chunks = await self.chunk_repo.list_by_document(doc.id)
            chunks_out = [
                {
                    "id": c.id,
                    "document_id": c.document_id,
                    "chunk_index": c.chunk_index,
                    "content": c.content,
                    "token_count": c.token_count,
                    "metadata": c.metadata_,
                    "created_at": c.created_at,
                }
                for c in chunks
            ]

        return {
            "id": doc.id,
            "business_id": doc.business_id,
            "title": doc.title,
            "source_type": doc.source_type,
            "mime_type": doc.mime_type,
            "status": doc.status,
            "error": doc.error,
            "version": doc.version,
            "embedding_model": doc.embedding_model,
            "embedding_dimension": doc.embedding_dimension,
            "chunk_count": int(chunk_count),
            "created_at": doc.created_at,
            "updated_at": doc.updated_at,
            "chunks": chunks_out,
        }

    async def create_text_document(
        self, title: str, content: str, source_type: str = "text", *, dispatch: bool = True
    ) -> dict[str, Any]:
        content_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()
        doc = await self.doc_repo.create(
            title=title.strip(),
            source_type=source_type,
            mime_type="text/plain",
            status="pending",
            version=1,
            content_hash=content_hash,
            raw_text=content,
        )
        await self.audit.log(
            "knowledge.document_created",
            actor_user_id=self.ctx.user_id,
            business_id=self.ctx.business_id,
            entity_type="knowledge_document",
            entity_id=str(doc.id),
        )
        await self.db.commit()
        await self.db.refresh(doc)
        if dispatch:
            _enqueue_kb_task(self.ctx.business_id, doc.id)
        return await self._serialize_doc(doc)

    async def create_file_document(
        self,
        filename: str,
        content_bytes: bytes,
        declared_mime: str | None = None,
        title: str | None = None,
        *,
        dispatch: bool = True,
    ) -> dict[str, Any]:
        ext, canonical_mime = validate_upload(filename, content_bytes, declared_mime)
        safe_name = sanitize_filename(filename)
        storage_key = f"kb/{self.ctx.business_id}/{uuid.uuid4().hex}{ext}"

        storage = get_storage_backend()
        await storage.save(storage_key, content_bytes, canonical_mime)

        doc = await self.doc_repo.create(
            title=(title or safe_name).strip(),
            source_type="pdf" if ext == ".pdf" else "manual",
            file_path=storage_key,
            mime_type=canonical_mime,
            status="pending",
            version=1,
            content_hash=hashlib.sha256(content_bytes).hexdigest(),
        )
        await self.audit.log(
            "knowledge.document_uploaded",
            actor_user_id=self.ctx.user_id,
            business_id=self.ctx.business_id,
            entity_type="knowledge_document",
            entity_id=str(doc.id),
            metadata={"filename": safe_name, "mime_type": canonical_mime},
        )
        await self.db.commit()
        await self.db.refresh(doc)
        if dispatch:
            _enqueue_kb_task(self.ctx.business_id, doc.id)
        return await self._serialize_doc(doc)

    async def list_documents(self, q: str | None = None) -> list[dict[str, Any]]:
        stmt = self.doc_repo.scoped_select().order_by(KnowledgeDocument.created_at.desc())
        if q and q.strip():
            term = f"%{q.strip()}%"
            stmt = stmt.where(
                or_(KnowledgeDocument.title.ilike(term), KnowledgeDocument.raw_text.ilike(term))
            )
        docs = list((await self.db.execute(stmt)).scalars().all())
        return [await self._serialize_doc(d) for d in docs]

    async def get_document(self, doc_id: UUID) -> dict[str, Any]:
        doc = await self.doc_repo.get_by_id(doc_id)
        if not doc:
            raise NotFoundError("KnowledgeDocument", str(doc_id))
        return await self._serialize_doc(doc, include_chunks=True)

    async def update_text_document(
        self,
        doc_id: UUID,
        *,
        title: str | None = None,
        content: str | None = None,
        dispatch: bool = True,
    ) -> dict[str, Any]:
        doc = await self.doc_repo.get_by_id(doc_id)
        if not doc:
            raise NotFoundError("KnowledgeDocument", str(doc_id))
        if title:
            doc.title = title.strip()
        if content is not None:
            doc.raw_text = content
            doc.file_path = None
            doc.content_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()
        doc.version = (doc.version or 1) + 1
        doc.status = "pending"
        doc.error = None
        await self.audit.log(
            "knowledge.document_updated",
            actor_user_id=self.ctx.user_id,
            business_id=self.ctx.business_id,
            entity_type="knowledge_document",
            entity_id=str(doc.id),
            metadata={"version": doc.version},
        )
        await self.db.commit()
        await self.db.refresh(doc)
        if dispatch:
            _enqueue_kb_task(self.ctx.business_id, doc.id)
        return await self._serialize_doc(doc)

    async def delete_document(self, doc_id: UUID) -> None:
        doc = await self.doc_repo.get_by_id(doc_id)
        if not doc:
            raise NotFoundError("KnowledgeDocument", str(doc_id))
        if doc.file_path:
            try:
                await get_storage_backend().delete(doc.file_path)
            except Exception:
                pass
        await self.doc_repo.delete_by_id(doc_id)
        await self.audit.log(
            "knowledge.document_deleted",
            actor_user_id=self.ctx.user_id,
            business_id=self.ctx.business_id,
            entity_type="knowledge_document",
            entity_id=str(doc_id),
            metadata={"title": doc.title},
        )
        await self.db.commit()

    async def reembed_all_documents(self, *, dispatch: bool = True) -> int:
        docs = await self.doc_repo.list_all(limit=500)
        for doc in docs:
            doc.status = "pending"
            doc.error = None
        await self.db.commit()
        if dispatch:
            for doc in docs:
                _enqueue_kb_task(self.ctx.business_id, doc.id)
        return len(docs)


class ProductService:
    """Manages structured product catalog & CSV import."""

    def __init__(self, db: AsyncSession, ctx: TenantContext):
        self.db = db
        self.ctx = ctx
        self.repo = ProductRepository(db, ctx)
        self.audit = AuditService(db)

    async def list_products(self, q: str | None = None) -> list[Product]:
        stmt = self.repo.scoped_select().order_by(Product.created_at.desc())
        if q and q.strip():
            term = f"%{q.strip()}%"
            stmt = stmt.where(
                or_(
                    Product.name.ilike(term),
                    Product.sku.ilike(term),
                    Product.category.ilike(term),
                    Product.description.ilike(term),
                )
            )
        return list((await self.db.execute(stmt)).scalars().all())

    async def create_product(self, data: ProductCreate) -> Product:
        prod = await self.repo.create(**data.model_dump())
        await self.audit.log(
            "product.created",
            actor_user_id=self.ctx.user_id,
            business_id=self.ctx.business_id,
            entity_type="product",
            entity_id=str(prod.id),
        )
        await self.db.commit()
        await self.db.refresh(prod)
        return prod

    async def update_product(self, product_id: UUID, data: ProductUpdate) -> Product:
        prod = await self.repo.get_by_id(product_id)
        if not prod:
            raise NotFoundError("Product", str(product_id))
        for k, v in data.model_dump(exclude_unset=True).items():
            setattr(prod, k, v)
        await self.db.commit()
        await self.db.refresh(prod)
        return prod

    async def delete_product(self, product_id: UUID) -> None:
        deleted = await self.repo.delete_by_id(product_id)
        if not deleted:
            raise NotFoundError("Product", str(product_id))
        await self.db.commit()

    def preview_csv(self, csv_content: str) -> dict[str, Any]:
        reader = csv.DictReader(io.StringIO(csv_content.strip()))
        headers = list(reader.fieldnames or [])
        if not headers:
            raise ValidationError("CSV file has no headers")
        rows = [row for row in reader]

        lower_map = {h.lower().strip(): h for h in headers}
        suggested = {
            "name": lower_map.get("name") or lower_map.get("product_name") or lower_map.get("title"),
            "price": lower_map.get("price") or lower_map.get("rate"),
            "currency": lower_map.get("currency"),
            "sku": lower_map.get("sku") or lower_map.get("code"),
            "category": lower_map.get("category"),
            "description": lower_map.get("description") or lower_map.get("details"),
            "availability_status": lower_map.get("availability_status") or lower_map.get("status"),
            "stock_quantity": lower_map.get("stock_quantity") or lower_map.get("stock"),
        }
        return {
            "headers": headers,
            "sample_rows": rows[:5],
            "total_rows": len(rows),
            "suggested_mapping": suggested,
        }

    async def import_csv(
        self, csv_content: str, mapping: dict[str, str | None]
    ) -> list[Product]:
        name_col = mapping.get("name")
        if not name_col:
            raise ValidationError("Column mapping must include 'name'")

        reader = csv.DictReader(io.StringIO(csv_content.strip()))
        imported: list[Product] = []
        for idx, row in enumerate(reader, start=1):
            pname = (row.get(name_col) or "").strip()
            if not pname:
                continue
            price_raw = (row.get(mapping.get("price") or "") or "").strip()
            price_val = None
            if price_raw:
                try:
                    price_val = float(re.sub(r"[^\d.]", "", price_raw))
                except ValueError as exc:
                    raise ValidationError(f"Row {idx}: invalid price '{price_raw}'") from exc

            stock_raw = (row.get(mapping.get("stock_quantity") or "") or "").strip()
            stock_val = int(stock_raw) if stock_raw.isdigit() else None

            avail = (row.get(mapping.get("availability_status") or "") or "in_stock").strip().lower()
            if avail not in {"in_stock", "out_of_stock", "preorder", "discontinued"}:
                avail = "in_stock"

            prod = await self.repo.create(
                name=pname,
                description=(row.get(mapping.get("description") or "") or "").strip() or None,
                category=(row.get(mapping.get("category") or "") or "").strip() or None,
                sku=(row.get(mapping.get("sku") or "") or "").strip() or None,
                price=price_val,
                currency=(row.get(mapping.get("currency") or "") or "NPR").strip().upper()[:10],
                availability_status=avail,
                stock_quantity=stock_val,
            )
            imported.append(prod)

        await self.audit.log(
            "product.csv_imported",
            actor_user_id=self.ctx.user_id,
            business_id=self.ctx.business_id,
            metadata={"imported_count": len(imported)},
        )
        await self.db.commit()
        return imported


class BusinessPolicyService:
    """Manages structured relational business policies."""

    def __init__(self, db: AsyncSession, ctx: TenantContext):
        self.db = db
        self.ctx = ctx
        self.repo = BusinessPolicyRepository(db, ctx)
        self.audit = AuditService(db)

    async def get_or_create(self) -> BusinessPolicy:
        pol = await self.repo.get_for_business()
        if pol is None:
            pol = await self.repo.create()
            await self.db.commit()
            await self.db.refresh(pol)
        return pol

    async def update(self, data: BusinessPolicyUpdate) -> BusinessPolicy:
        pol = await self.get_or_create()
        for k, v in data.model_dump(exclude_unset=True).items():
            setattr(pol, k, v)
        await self.audit.log(
            "business_policy.updated",
            actor_user_id=self.ctx.user_id,
            business_id=self.ctx.business_id,
        )
        await self.db.commit()
        await self.db.refresh(pol)
        return pol


class KnowledgeRetriever:
    """Hybrid vector + keyword RRF retrieval & structured product lookup (strictly tenant-scoped)."""

    def __init__(self, db: AsyncSession, ctx: TenantContext):
        self.db = db
        self.ctx = ctx
        self.prod_repo = ProductRepository(db, ctx)

    async def lookup_products(self, query: str, limit: int = 5) -> list[dict[str, Any]]:
        terms = re.findall(r"[\w\u0900-\u097f]+", query.lower())
        expanded = set(terms)
        for t in terms:
            if t in ROMAN_NEPALI_SYNONYMS:
                expanded.update(ROMAN_NEPALI_SYNONYMS[t])

        products = await self.prod_repo.list_all(limit=200)
        scored: list[tuple[int, Product]] = []
        for p in products:
            if not p.is_active:
                continue
            haystack = " ".join(
                str(x or "") for x in [p.name, p.sku, p.category, p.description]
            ).lower()
            hits = sum(1 for tok in expanded if len(tok) >= 2 and tok in haystack)
            if hits > 0:
                scored.append((hits, p))

        scored.sort(key=lambda pair: pair[0], reverse=True)
        return [
            {
                "id": str(p.id),
                "name": p.name,
                "sku": p.sku,
                "category": p.category,
                "price": float(p.price) if p.price is not None else None,
                "currency": p.currency,
                "availability_status": p.availability_status,
                "stock_quantity": p.stock_quantity,
                "description": p.description,
                "updated_at": p.updated_at.isoformat() if p.updated_at else None,
            }
            for _, p in scored[:limit]
        ]

    async def retrieve(
        self,
        query: str,
        *,
        top_k: int = 5,
        min_score_threshold: float = 0.012,
        query_embedding: list[float] | None = None,
    ) -> dict[str, Any]:
        """Hybrid vector + keyword RRF retrieval filtered strictly to business_id & ready docs."""
        rows = (
            await self.db.execute(
                select(KnowledgeChunk, KnowledgeDocument.title)
                .join(KnowledgeDocument, KnowledgeDocument.id == KnowledgeChunk.document_id)
                .where(
                    KnowledgeChunk.business_id == self.ctx.business_id,
                    KnowledgeDocument.business_id == self.ctx.business_id,
                    KnowledgeDocument.status == "ready",
                )
            )
        ).all()

        matched_products = await self.lookup_products(query)
        if not rows:
            return {
                "has_relevant_knowledge": False,
                "message": "no relevant knowledge",
                "sources": [],
                "matched_products": matched_products,
            }

        if query_embedding is None:
            llm = LLMClient()
            vecs = await llm.embed([query])
            query_embedding = vecs[0] if vecs else []

        query_tokens = {
            t for t in re.findall(r"[\w\u0900-\u097f]+", query.lower()) if len(t) >= 2
        }

        vec_scored: list[tuple[float, KnowledgeChunk, str]] = []
        kw_scored: list[tuple[int, KnowledgeChunk, str]] = []

        for chunk, title in rows:
            vec = chunk.embedding if isinstance(chunk.embedding, list) else list(chunk.embedding or [])
            sim = _cosine_similarity(query_embedding, vec)
            vec_scored.append((sim, chunk, title))

            content_lower = chunk.content.lower()
            kw_hits = sum(1 for tok in query_tokens if tok in content_lower)
            if kw_hits > 0:
                kw_scored.append((kw_hits, chunk, title))

        vec_scored.sort(key=lambda x: x[0], reverse=True)
        kw_scored.sort(key=lambda x: x[0], reverse=True)

        # Reciprocal Rank Fusion
        rrf_scores: dict[UUID, float] = {}
        raw_sim_by_id: dict[UUID, float] = {}
        chunk_map: dict[UUID, tuple[KnowledgeChunk, str]] = {}

        for rank, (sim, ch, title) in enumerate(vec_scored, start=1):
            raw_sim_by_id[ch.id] = sim
            chunk_map[ch.id] = (ch, title)
            if sim >= 0.12:
                rrf_scores[ch.id] = rrf_scores.get(ch.id, 0.0) + 1.0 / (60.0 + rank)

        for rank, (hits, ch, title) in enumerate(kw_scored, start=1):
            chunk_map[ch.id] = (ch, title)
            rrf_scores[ch.id] = rrf_scores.get(ch.id, 0.0) + (1.2 if hits >= 2 else 0.9) / (60.0 + rank)

        ranked_ids = sorted(rrf_scores.keys(), key=lambda cid: rrf_scores[cid], reverse=True)

        sources: list[dict[str, Any]] = []
        for cid in ranked_ids[:top_k]:
            score = rrf_scores[cid]
            if score < min_score_threshold:
                continue
            ch, title = chunk_map[cid]
            meta = ch.metadata_ or {}
            sources.append({
                "chunk_id": ch.id,
                "document_id": ch.document_id,
                "document_title": title,
                "page": meta.get("page"),
                "heading": meta.get("heading"),
                "content": ch.content,
                "score": round(score, 4),
            })

        if not sources:
            return {
                "has_relevant_knowledge": False,
                "message": "no relevant knowledge",
                "sources": [],
                "matched_products": matched_products,
            }

        return {
            "has_relevant_knowledge": True,
            "message": None,
            "sources": sources,
            "matched_products": matched_products,
        }
