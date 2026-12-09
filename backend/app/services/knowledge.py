"""Knowledge base document extraction, semantic chunking, indexing, and tenant-scoped RAG search."""

import io
import re
from dataclasses import dataclass
from typing import Optional
from uuid import UUID

from docx import Document as DocxDocument
from pypdf import PdfReader
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import DocumentChunk, KnowledgeArticle, KnowledgeDocument
from app.services.embeddings import cosine_similarity, generate_embedding, generate_embeddings_batch


@dataclass
class RetrievedChunk:
    chunk_id: UUID
    source_type: str  # "article" | "document"
    source_id: UUID
    source_title: str
    content: str
    score: float


def extract_text_from_bytes(file_type: str, data: bytes) -> str:
    """Extract readable text from PDF, DOCX, or TXT/MD bytes."""
    ft = file_type.lower().lstrip(".")
    if ft in {"txt", "md"}:
        return data.decode("utf-8", errors="replace").strip()

    if ft == "pdf":
        reader = PdfReader(io.BytesIO(data))
        pages = [page.extract_text() or "" for page in reader.pages]
        return "\n\n".join(p.strip() for p in pages if p.strip()).strip()

    if ft == "docx":
        doc = DocxDocument(io.BytesIO(data))
        paragraphs = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
        return "\n\n".join(paragraphs).strip()

    raise ValueError(f"Unsupported document file type: {file_type}")


def chunk_text(text: str, chunk_size: int = 550, overlap: int = 100) -> list[str]:
    """Split text cleanly into overlapping semantic chunks."""
    cleaned = re.sub(r"\s+", " ", text or "").strip()
    if not cleaned:
        return []
    if len(cleaned) <= chunk_size:
        return [cleaned]

    chunks: list[str] = []
    start = 0
    while start < len(cleaned):
        end = min(len(cleaned), start + chunk_size)
        if end < len(cleaned):
            last_period = cleaned.rfind(". ", start, end)
            last_space = cleaned.rfind(" ", start, end)
            split_at = last_period + 1 if last_period > start + chunk_size // 2 else last_space
            if split_at > start:
                end = split_at
        piece = cleaned[start:end].strip()
        if piece:
            chunks.append(piece)
        if end >= len(cleaned):
            break
        start = max(end - overlap, start + 1)
    return chunks


async def index_knowledge_article(session: AsyncSession, article: KnowledgeArticle) -> int:
    """Re-index a knowledge article's chunks scoped to its organization."""
    await session.execute(
        delete(DocumentChunk).where(
            DocumentChunk.organization_id == article.organization_id,
            DocumentChunk.article_id == article.id,
        )
    )
    if article.status != "published":
        await session.flush()
        return 0

    full_text = f"{article.title}\n\n{article.content_markdown}"
    pieces = chunk_text(full_text)
    if not pieces:
        return 0
    vectors = generate_embeddings_batch(pieces)
    for idx, (piece, vec) in enumerate(zip(pieces, vectors)):
        session.add(
            DocumentChunk(
                organization_id=article.organization_id,
                article_id=article.id,
                chunk_index=idx,
                content=piece,
                token_count=max(1, len(piece.split())),
                embedding=vec,
                metadata_json={"title": article.title, "version": article.version, "is_public": article.is_public},
                is_approved=article.is_ai_approved,
            )
        )
    await session.flush()
    return len(pieces)


async def index_knowledge_document(
    session: AsyncSession,
    document: KnowledgeDocument,
    raw_bytes: bytes,
) -> int:
    """Extract, chunk, embed, and store a document's chunks."""
    document.indexing_status = "processing"
    await session.flush()
    try:
        text = extract_text_from_bytes(document.file_type, raw_bytes)
        if not text:
            raise ValueError("No extractable text found in document")

        await session.execute(
            delete(DocumentChunk).where(
                DocumentChunk.organization_id == document.organization_id,
                DocumentChunk.document_id == document.id,
            )
        )
        pieces = chunk_text(text)
        vectors = generate_embeddings_batch(pieces)
        for idx, (piece, vec) in enumerate(zip(pieces, vectors)):
            session.add(
                DocumentChunk(
                    organization_id=document.organization_id,
                    document_id=document.id,
                    chunk_index=idx,
                    content=piece,
                    token_count=max(1, len(piece.split())),
                    embedding=vec,
                    metadata_json={"title": document.title, "filename": document.original_filename},
                    is_approved=document.is_ai_approved,
                )
            )
        document.chunk_count = len(pieces)
        document.indexing_status = "indexed"
        document.error_message = None
        await session.flush()
        return len(pieces)
    except Exception as exc:
        document.indexing_status = "failed"
        document.error_message = str(exc)
        await session.flush()
        raise


async def search_organization_knowledge(
    session: AsyncSession,
    organization_id: UUID,
    query: str,
    top_k: int = 5,
    public_only: bool = False,
    approved_only: bool = True,
) -> list[RetrievedChunk]:
    """Perform strict tenant-isolated semantic search across approved knowledge chunks."""
    query_vec = generate_embedding(query)

    stmt = select(DocumentChunk).where(DocumentChunk.organization_id == organization_id)
    if approved_only:
        stmt = stmt.where(DocumentChunk.is_approved.is_(True))

    chunks = (await session.execute(stmt)).scalars().all()
    if not chunks:
        return []

    article_ids = {c.article_id for c in chunks if c.article_id is not None}
    doc_ids = {c.document_id for c in chunks if c.document_id is not None}

    articles_map: dict[UUID, KnowledgeArticle] = {}
    if article_ids:
        arts = (
            await session.execute(
                select(KnowledgeArticle).where(
                    KnowledgeArticle.organization_id == organization_id,
                    KnowledgeArticle.id.in_(article_ids),
                )
            )
        ).scalars().all()
        articles_map = {a.id: a for a in arts}

    docs_map: dict[UUID, KnowledgeDocument] = {}
    if doc_ids:
        docs = (
            await session.execute(
                select(KnowledgeDocument).where(
                    KnowledgeDocument.organization_id == organization_id,
                    KnowledgeDocument.id.in_(doc_ids),
                )
            )
        ).scalars().all()
        docs_map = {d.id: d for d in docs}

    scored: list[RetrievedChunk] = []
    query_terms = set(re.findall(r"[a-z0-9]{3,}", query.lower()))

    for chunk in chunks:
        if chunk.article_id is not None:
            art = articles_map.get(chunk.article_id)
            if not art or art.status != "published":
                continue
            if public_only and not art.is_public:
                continue
            source_type = "article"
            source_id = art.id
            source_title = art.title
        elif chunk.document_id is not None:
            if public_only:
                continue
            doc = docs_map.get(chunk.document_id)
            if not doc or doc.indexing_status != "indexed":
                continue
            source_type = "document"
            source_id = doc.id
            source_title = doc.title
        else:
            continue

        sim = cosine_similarity(query_vec, chunk.embedding)
        # Small lexical overlap boost for exact terminology match
        chunk_terms = set(re.findall(r"[a-z0-9]{3,}", chunk.content.lower()))
        lexical_overlap = (len(query_terms & chunk_terms) / max(1, len(query_terms))) if query_terms else 0.0
        combined = round(min(1.0, sim * 0.75 + lexical_overlap * 0.25), 4)
        if combined > 0.05:
            scored.append(
                RetrievedChunk(
                    chunk_id=chunk.id,
                    source_type=source_type,
                    source_id=source_id,
                    source_title=source_title,
                    content=chunk.content,
                    score=combined,
                )
            )

    scored.sort(key=lambda item: item.score, reverse=True)
    return scored[:top_k]
