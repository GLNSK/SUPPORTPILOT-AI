"""Phase 6 tests: Knowledge base article versioning, document indexing, and tenant-isolated RAG."""

import io

import pytest
from docx import Document as DocxDocument
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_kb_articles_docx_indexing_and_zero_cross_org_leakage(client: AsyncClient) -> None:
    org_a = (
        await client.post(
            "/api/v1/auth/register",
            json={
                "organization_name": "ShopOne",
                "organization_slug": "shop-one",
                "full_name": "Owner A",
                "email": "a@shopone.example.com",
                "password": "Password!123",
            },
        )
    ).json()
    org_b = (
        await client.post(
            "/api/v1/auth/register",
            json={
                "organization_name": "ShopTwo",
                "organization_slug": "shop-two",
                "full_name": "Owner B",
                "email": "b@shoptwo.example.com",
                "password": "Password!123",
            },
        )
    ).json()

    headers_a = {"Authorization": f"Bearer {org_a['access_token']}"}
    headers_b = {"Authorization": f"Bearer {org_b['access_token']}"}

    # Org A creates and updates a KB article
    art = await client.post(
        "/api/v1/knowledge/articles",
        headers=headers_a,
        json={
            "title": "Refund Policy for ShopOne",
            "content_markdown": "ShopOne provides full refunds within 14 days for unopened electronics using code REFUND14.",
            "status": "published",
            "is_public": True,
            "is_ai_approved": True,
        },
    )
    assert art.status_code == 201
    art_id = art.json()["id"]
    assert art.json()["version"] == 1

    patched = await client.patch(
        f"/api/v1/knowledge/articles/{art_id}",
        headers=headers_a,
        json={"content_markdown": "ShopOne provides full refunds within 30 days using code REFUND30."},
    )
    assert patched.status_code == 200
    assert patched.json()["version"] == 2

    # Org A uploads a DOCX document
    docx_buf = io.BytesIO()
    doc = DocxDocument()
    doc.add_paragraph("Warranty claims require serial number verification and original invoice PDF.")
    doc.save(docx_buf)
    docx_buf.seek(0)

    up = await client.post(
        "/api/v1/knowledge/documents",
        headers=headers_a,
        data={"title": "Warranty Handbook", "is_ai_approved": "true"},
        files={"file": ("warranty.docx", docx_buf.read(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
    )
    assert up.status_code == 201
    assert up.json()["indexing_status"] == "indexed"
    assert up.json()["chunk_count"] >= 1

    # Org A semantic search retrieves both REFUND30 and Warranty Handbook
    search_a = await client.post(
        "/api/v1/knowledge/search",
        headers=headers_a,
        json={"query": "How many days for refund REFUND30?", "top_k": 3},
    )
    assert search_a.status_code == 200
    assert len(search_a.json()["results"]) >= 1
    assert "REFUND30" in search_a.json()["results"][0]["content"]

    # Org B searches the exact same phrase -> MUST get 0 results from Org A
    search_b = await client.post(
        "/api/v1/knowledge/search",
        headers=headers_b,
        json={"query": "ShopOne REFUND30 warranty serial number", "top_k": 5},
    )
    assert search_b.status_code == 200
    assert search_b.json()["results"] == []
