"""Knowledge base articles, PDF/DOCX/TXT document indexing, and tenant-scoped semantic search."""

import re
from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, UploadFile, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import AuthContext, get_auth_context, require_roles
from app.core.database import get_db
from app.core.exceptions import AppException
from app.core.permissions import RoleName
from app.models import KnowledgeArticle, KnowledgeDocument
from app.schemas.domain import (
    KnowledgeArticleCreate,
    KnowledgeArticleOut,
    KnowledgeArticleUpdate,
    KnowledgeDocumentOut,
    KnowledgeSearchRequest,
)
from app.services.billing import check_entitlement
from app.services.knowledge import (
    index_knowledge_article,
    index_knowledge_document,
    search_organization_knowledge,
)
from app.services.storage import save_upload

router = APIRouter(prefix="/knowledge", tags=["Knowledge Base & RAG"])


def _slugify(title: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    return slug[:150] or "article"


@router.get("/articles", response_model=list[KnowledgeArticleOut])
async def list_articles(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> list[KnowledgeArticleOut]:
    stmt = select(KnowledgeArticle).where(KnowledgeArticle.organization_id == ctx.organization_id)
    if ctx.role == RoleName.CUSTOMER.value:
        stmt = stmt.where(
            KnowledgeArticle.status == "published",
            KnowledgeArticle.is_public.is_(True),
        )
    rows = (await db.execute(stmt.order_by(KnowledgeArticle.updated_at.desc()))).scalars().all()
    return [KnowledgeArticleOut.model_validate(a) for a in rows]


@router.post("/articles", response_model=KnowledgeArticleOut, status_code=status.HTTP_201_CREATED)
async def create_article(
    payload: KnowledgeArticleCreate,
    ctx: AuthContext = Depends(
        require_roles(RoleName.ORG_OWNER.value, RoleName.SUPPORT_MANAGER.value, RoleName.SUPPORT_AGENT.value)
    ),
    db: AsyncSession = Depends(get_db),
) -> KnowledgeArticleOut:
    base_slug = _slugify(payload.title)
    slug = base_slug
    idx = 1
    while (
        await db.execute(
            select(KnowledgeArticle).where(
                KnowledgeArticle.organization_id == ctx.organization_id,
                KnowledgeArticle.slug == slug,
            )
        )
    ).scalar_one_or_none():
        idx += 1
        slug = f"{base_slug}-{idx}"

    article = KnowledgeArticle(
        organization_id=ctx.organization_id,
        category_id=payload.category_id,
        author_user_id=ctx.user.id,
        title=payload.title.strip(),
        slug=slug,
        content_markdown=payload.content_markdown.strip(),
        status=payload.status,
        is_public=payload.is_public,
        is_ai_approved=payload.is_ai_approved,
        version=1,
        published_at=datetime.now(timezone.utc) if payload.status == "published" else None,
    )
    db.add(article)
    await db.flush()
    await index_knowledge_article(db, article)
    await db.commit()
    await db.refresh(article)
    return KnowledgeArticleOut.model_validate(article)


@router.patch("/articles/{article_id}", response_model=KnowledgeArticleOut)
async def update_article(
    article_id: UUID,
    payload: KnowledgeArticleUpdate,
    ctx: AuthContext = Depends(
        require_roles(RoleName.ORG_OWNER.value, RoleName.SUPPORT_MANAGER.value, RoleName.SUPPORT_AGENT.value)
    ),
    db: AsyncSession = Depends(get_db),
) -> KnowledgeArticleOut:
    article = (
        await db.execute(
            select(KnowledgeArticle).where(
                KnowledgeArticle.id == article_id,
                KnowledgeArticle.organization_id == ctx.organization_id,
            )
        )
    ).scalar_one_or_none()
    if article is None:
        raise AppException(status.HTTP_404_NOT_FOUND, "ARTICLE_NOT_FOUND", "Knowledge article not found")

    if payload.title is not None:
        article.title = payload.title.strip()
    if payload.content_markdown is not None:
        article.content_markdown = payload.content_markdown.strip()
    if payload.status is not None:
        article.status = payload.status
        if payload.status == "published" and article.published_at is None:
            article.published_at = datetime.now(timezone.utc)
    if payload.is_public is not None:
        article.is_public = payload.is_public
    if payload.is_ai_approved is not None:
        article.is_ai_approved = payload.is_ai_approved

    article.version += 1
    await index_knowledge_article(db, article)
    await db.commit()
    await db.refresh(article)
    return KnowledgeArticleOut.model_validate(article)


@router.get("/documents", response_model=list[KnowledgeDocumentOut])
async def list_documents(
    ctx: AuthContext = Depends(
        require_roles(RoleName.ORG_OWNER.value, RoleName.SUPPORT_MANAGER.value, RoleName.SUPPORT_AGENT.value)
    ),
    db: AsyncSession = Depends(get_db),
) -> list[KnowledgeDocumentOut]:
    rows = (
        await db.execute(
            select(KnowledgeDocument)
            .where(KnowledgeDocument.organization_id == ctx.organization_id)
            .order_by(KnowledgeDocument.created_at.desc())
        )
    ).scalars().all()
    return [KnowledgeDocumentOut.model_validate(d) for d in rows]


@router.post("/documents", response_model=KnowledgeDocumentOut, status_code=status.HTTP_201_CREATED)
async def upload_knowledge_document(
    title: str = Form(...),
    is_ai_approved: bool = Form(True),
    file: UploadFile = File(...),
    ctx: AuthContext = Depends(require_roles(RoleName.ORG_OWNER.value, RoleName.SUPPORT_MANAGER.value)),
    db: AsyncSession = Depends(get_db),
) -> KnowledgeDocumentOut:
    assert ctx.organization_id is not None
    await check_entitlement(db, ctx.organization_id, "kb_doc")

    safe_name, storage_key, _, size_bytes, _, raw_bytes = await save_upload(
        file,
        organization_id=ctx.organization_id,
        subfolder="knowledge",
        allowed_exts={".pdf", ".docx", ".txt", ".md"},
    )
    ext = safe_name.rsplit(".", 1)[-1].lower()
    file_type = "txt" if ext == "md" else ext

    doc = KnowledgeDocument(
        organization_id=ctx.organization_id,
        uploaded_by_user_id=ctx.user.id,
        title=title.strip(),
        original_filename=safe_name,
        storage_key=storage_key,
        file_type=file_type,
        size_bytes=size_bytes,
        is_ai_approved=is_ai_approved,
        indexing_status="pending",
    )
    db.add(doc)
    await db.flush()
    await index_knowledge_document(db, doc, raw_bytes)
    await db.commit()
    await db.refresh(doc)
    return KnowledgeDocumentOut.model_validate(doc)


@router.post("/search")
async def search_knowledge(
    payload: KnowledgeSearchRequest,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> dict:
    assert ctx.organization_id is not None
    public_only = ctx.role == RoleName.CUSTOMER.value
    chunks = await search_organization_knowledge(
        session=db,
        organization_id=ctx.organization_id,
        query=payload.query,
        top_k=payload.top_k,
        public_only=public_only,
        approved_only=not public_only,
    )
    return {
        "query": payload.query,
        "results": [
            {
                "chunk_id": str(c.chunk_id),
                "source_type": c.source_type,
                "source_id": str(c.source_id),
                "source_title": c.source_title,
                "content": c.content,
                "score": c.score,
            }
            for c in chunks
        ],
    }
