"""Secure document validation, text extraction, semantic chunking, and embedding pipeline."""

import hashlib
import io
import os
import re
import zipfile
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.llm import LLMClient, count_tokens
from app.core.config import get_settings
from app.core.dependencies import set_rls_context
from app.core.exceptions import ValidationError
from app.integrations.storage.base import get_storage_backend
from app.models.domain import KnowledgeChunk, KnowledgeDocument

ALLOWED_EXTENSIONS = {".pdf", ".txt", ".md", ".docx", ".csv"}
BLOCKED_EXTENSIONS = {
    ".exe", ".dll", ".bat", ".cmd", ".sh", ".ps1", ".js", ".msi",
    ".zip", ".tar", ".gz", ".rar", ".7z", ".iso", ".bin", ".php", ".py",
}

EXPECTED_MIME_BY_EXT = {
    ".pdf": {"application/pdf"},
    ".txt": {"text/plain", "application/octet-stream"},
    ".md": {"text/markdown", "text/plain", "application/octet-stream"},
    ".csv": {"text/csv", "text/plain", "application/vnd.ms-excel", "application/octet-stream"},
    ".docx": {
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/zip",
        "application/octet-stream",
    },
}


@dataclass
class ExtractedSection:
    text: str
    heading: str | None = None
    page: int | None = None


def sanitize_filename(filename: str) -> str:
    base = os.path.basename(filename or "upload.txt")
    cleaned = re.sub(r"[^A-Za-z0-9._\-\u0900-\u097f]", "_", base)
    return cleaned[:150] or "upload.txt"


def validate_upload(
    filename: str, content: bytes, declared_mime: str | None = None
) -> tuple[str, str]:
    """
    Validate extension, reject executables/archives, enforce max size,
    and verify actual magic bytes / file structure.
    Returns (extension, canonical_mime).
    """
    settings = get_settings()
    max_bytes = settings.kb_max_upload_mb * 1024 * 1024
    if not content:
        raise ValidationError("Uploaded file is empty")
    if len(content) > max_bytes:
        raise ValidationError(
            f"File exceeds maximum allowed size of {settings.kb_max_upload_mb}MB"
        )

    safe_name = sanitize_filename(filename)
    _, ext = os.path.splitext(safe_name.lower())

    if ext in BLOCKED_EXTENSIONS or ext not in ALLOWED_EXTENSIONS:
        raise ValidationError(
            f"Unsupported file type '{ext or 'unknown'}'. Allowed: PDF, TXT, MD, DOCX, CSV."
        )

    if declared_mime:
        norm_mime = declared_mime.split(";")[0].strip().lower()
        if norm_mime and norm_mime not in EXPECTED_MIME_BY_EXT[ext]:
            raise ValidationError(
                f"Content type '{norm_mime}' does not match extension '{ext}'"
            )

    # Magic-byte / structural verification (never trust extension alone)
    if content.startswith(b"MZ") or content.startswith(b"\x7fELF"):
        raise ValidationError("Executable binaries are forbidden")

    if ext == ".pdf":
        if not content.lstrip().startswith(b"%PDF-"):
            raise ValidationError("Invalid PDF file: missing %PDF header")
        return ext, "application/pdf"

    if ext == ".docx":
        if not content.startswith(b"PK\x03\x04"):
            raise ValidationError("Invalid DOCX file: expected OOXML archive")
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as zf:
                if "word/document.xml" not in zf.namelist():
                    raise ValidationError(
                        "Invalid DOCX file: archives are not allowed unless valid DOCX"
                    )
        except zipfile.BadZipFile as exc:
            raise ValidationError("Corrupted DOCX file") from exc
        return ext, "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

    # Reject zip archives masquerading as txt/md/csv
    if content.startswith(b"PK\x03\x04") or content.startswith(b"\x1f\x8b"):
        raise ValidationError("Archive files are not permitted")

    try:
        content.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValidationError("Text files must be UTF-8 encoded") from exc

    mime_map = {".txt": "text/plain", ".md": "text/markdown", ".csv": "text/csv"}
    return ext, mime_map[ext]


def extract_sections(ext: str, content: bytes) -> list[ExtractedSection]:
    """Extract text preserving headings, page numbers, and Nepali Devanagari UTF-8."""
    if ext == ".pdf":
        try:
            from pypdf import PdfReader
            reader = PdfReader(io.BytesIO(content))
        except Exception as exc:
            raise ValidationError(f"Could not parse PDF: {exc}") from exc

        sections: list[ExtractedSection] = []
        for idx, page in enumerate(reader.pages, start=1):
            txt = (page.extract_text() or "").strip()
            if txt:
                sections.append(ExtractedSection(text=txt, page=idx))
        if not sections:
            raise ValidationError(
                "PDF contains no extractable text layer (it appears to be a scanned image PDF; OCR is not enabled)."
            )
        return sections

    if ext == ".docx":
        try:
            import docx
            doc = docx.Document(io.BytesIO(content))
        except Exception as exc:
            raise ValidationError(f"Could not parse DOCX: {exc}") from exc

        sections = []
        current_heading: str | None = None
        buf: list[str] = []
        for para in doc.paragraphs:
            txt = para.text.strip()
            if not txt:
                continue
            style_name = (para.style.name or "").lower() if para.style else ""
            if "heading" in style_name:
                if buf:
                    sections.append(ExtractedSection(text="\n".join(buf), heading=current_heading))
                    buf = []
                current_heading = txt
            else:
                buf.append(txt)
        if buf:
            sections.append(ExtractedSection(text="\n".join(buf), heading=current_heading))
        if not sections:
            raise ValidationError("DOCX file contains no readable text")
        return sections

    # .txt, .md, .csv
    text_str = content.decode("utf-8").strip()
    if not text_str:
        raise ValidationError("Document contains no text")

    if ext == ".md":
        sections = []
        current_heading = None
        buf = []
        for line in text_str.splitlines():
            m = re.match(r"^#{1,6}\s+(.+)$", line.strip())
            if m:
                if buf:
                    sections.append(
                        ExtractedSection(text="\n".join(buf).strip(), heading=current_heading)
                    )
                    buf = []
                current_heading = m.group(1).strip()
            else:
                buf.append(line)
        if buf and "\n".join(buf).strip():
            sections.append(ExtractedSection(text="\n".join(buf).strip(), heading=current_heading))
        return sections or [ExtractedSection(text=text_str)]

    return [ExtractedSection(text=text_str)]


def detect_script_language(text: str) -> str:
    if not text:
        return "en"
    dev = sum(1 for c in text if "\u0900" <= c <= "\u097f")
    alpha = sum(1 for c in text if c.isalpha()) or 1
    ratio = dev / alpha
    if ratio >= 0.6:
        return "ne"
    if ratio >= 0.15:
        return "mixed"
    return "en"


def _split_sentences(text: str) -> list[str]:
    """Split on English & Devanagari (।) sentence boundaries without mid-sentence breaks."""
    parts = re.split(r"(?<=[.!?।])\s+", text.strip())
    return [p.strip() for p in parts if p.strip()]


def chunk_sections(
    sections: list[ExtractedSection],
    *,
    target_tokens: int | None = None,
    overlap_tokens: int | None = None,
    doc_title: str = "",
) -> list[dict[str, Any]]:
    """Semantic-aware chunking by headings, paragraphs, and sentences with overlap."""
    settings = get_settings()
    target = target_tokens or settings.kb_chunk_target_tokens
    overlap = overlap_tokens or settings.kb_chunk_overlap_tokens

    chunks: list[dict[str, Any]] = []
    for sec in sections:
        paragraphs = [p.strip() for p in re.split(r"\n\s*\n", sec.text) if p.strip()]
        units: list[str] = []
        for para in paragraphs:
            if count_tokens(para) <= target:
                units.append(para)
            else:
                units.extend(_split_sentences(para))

        current_units: list[str] = []
        current_tokens = 0

        def _flush() -> None:
            nonlocal current_units, current_tokens
            if not current_units:
                return
            content_str = " ".join(current_units).strip()
            if content_str:
                chunks.append({
                    "chunk_index": len(chunks),
                    "content": content_str,
                    "token_count": count_tokens(content_str),
                    "metadata": {
                        "source_label": doc_title,
                        "heading": sec.heading,
                        "page": sec.page,
                        "language": detect_script_language(content_str),
                    },
                })
            # Build overlap tail from trailing units up to `overlap` tokens
            overlap_buf: list[str] = []
            overlap_toks = 0
            for u in reversed(current_units):
                ut = count_tokens(u)
                if overlap_toks + ut <= overlap:
                    overlap_buf.insert(0, u)
                    overlap_toks += ut
                else:
                    break
            current_units = overlap_buf
            current_tokens = overlap_toks

        for unit in units:
            ut = count_tokens(unit)
            if current_units and current_tokens + ut > target:
                _flush()
            current_units.append(unit)
            current_tokens += ut

        if current_units:
            # Flush remaining without looping infinitely on overlap
            content_str = " ".join(current_units).strip()
            if content_str and (
                not chunks or chunks[-1]["content"] != content_str
            ):
                chunks.append({
                    "chunk_index": len(chunks),
                    "content": content_str,
                    "token_count": count_tokens(content_str),
                    "metadata": {
                        "source_label": doc_title,
                        "heading": sec.heading,
                        "page": sec.page,
                        "language": detect_script_language(content_str),
                    },
                })

    return chunks


async def process_knowledge_document_async(
    db: AsyncSession, business_id: UUID, document_id: UUID
) -> None:
    """Ingest a pending KnowledgeDocument: extract -> chunk -> embed -> store."""
    await set_rls_context(db, business_id=business_id)
    settings = get_settings()

    doc = (
        await db.execute(
            select(KnowledgeDocument).where(
                KnowledgeDocument.id == document_id,
                KnowledgeDocument.business_id == business_id,
            )
        )
    ).scalar_one_or_none()
    if doc is None:
        return

    doc.status = "processing"
    doc.error = None
    await db.commit()

    try:
        if doc.file_path:
            storage = get_storage_backend()
            raw_bytes = await storage.read(doc.file_path)
            _, ext = os.path.splitext(doc.file_path.lower())
            sections = extract_sections(ext, raw_bytes)
            doc.content_hash = hashlib.sha256(raw_bytes).hexdigest()
        elif doc.raw_text:
            sections = [ExtractedSection(text=doc.raw_text, heading=doc.title)]
            doc.content_hash = hashlib.sha256(doc.raw_text.encode("utf-8")).hexdigest()
        else:
            raise ValidationError("Document has neither file_path nor text content")

        chunk_dicts = chunk_sections(sections, doc_title=doc.title)
        if not chunk_dicts:
            raise ValidationError("No text chunks produced from document")

        llm = LLMClient()
        vectors = await llm.embed([c["content"] for c in chunk_dicts])

        # Replace existing chunks cleanly in same transaction
        await db.execute(
            delete(KnowledgeChunk).where(
                KnowledgeChunk.business_id == business_id,
                KnowledgeChunk.document_id == doc.id,
            )
        )

        for cdict, vec in zip(chunk_dicts, vectors, strict=True):
            db.add(
                KnowledgeChunk(
                    business_id=business_id,
                    document_id=doc.id,
                    chunk_index=cdict["chunk_index"],
                    content=cdict["content"],
                    embedding=vec,
                    token_count=cdict["token_count"],
                    metadata_=cdict["metadata"],
                )
            )

        doc.status = "ready"
        doc.error = None
        doc.embedding_model = settings.embedding_model
        doc.embedding_dimension = settings.embedding_dimension
        await db.commit()
        try:
            from app.services.analytics import increment_usage
            await increment_usage(db, business_id, "knowledge_embeddings", len(chunk_dicts))
        except Exception:
            pass
    except Exception as exc:
        await db.rollback()
        await set_rls_context(db, business_id=business_id)
        doc_err = (
            await db.execute(
                select(KnowledgeDocument).where(
                    KnowledgeDocument.id == document_id,
                    KnowledgeDocument.business_id == business_id,
                )
            )
        ).scalar_one_or_none()
        if doc_err:
            doc_err.status = "failed"
            doc_err.error = str(exc)
            await db.commit()
