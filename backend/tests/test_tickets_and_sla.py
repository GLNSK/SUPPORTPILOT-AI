"""Phase 5 tests: Ticket lifecycle, SLA deadlines, internal notes isolation, attachments & CSAT."""

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_full_ticket_lifecycle_and_portal_isolation(client: AsyncClient) -> None:
    # 1. Onboard Org
    org = (
        await client.post(
            "/api/v1/auth/register",
            json={
                "organization_name": "Orbit Tech",
                "organization_slug": "orbit-tech",
                "full_name": "Orbit Owner",
                "email": "owner@orbit.example.com",
                "password": "Password!123",
            },
        )
    ).json()
    owner_headers = {"Authorization": f"Bearer {org['access_token']}"}

    # 2. Customer registers on Orbit portal
    cust = (
        await client.post(
            "/api/v1/auth/portal/register",
            json={
                "organization_slug": "orbit-tech",
                "full_name": "Jane Customer",
                "email": "jane@customer.example.com",
                "password": "CustomerPass!123",
            },
        )
    ).json()
    cust_headers = {"Authorization": f"Bearer {cust['access_token']}"}

    # 3. Customer submits ticket
    created = await client.post(
        "/api/v1/tickets",
        headers=cust_headers,
        json={
            "subject": "Cannot log in after password reset",
            "description": "Reset link says expired immediately when clicked.",
            "priority": "high",
        },
    )
    assert created.status_code == 201
    ticket = created.json()
    ticket_id = ticket["id"]
    assert ticket["first_response_due_at"] is not None
    assert ticket["resolution_due_at"] is not None

    # 4. Agent adds an internal note AND a public reply
    note_resp = await client.post(
        f"/api/v1/tickets/{ticket_id}/messages",
        headers=owner_headers,
        json={"body": "Internal check: reset token TTL looks misconfigured.", "is_internal_note": True},
    )
    assert note_resp.status_code == 201

    reply_resp = await client.post(
        f"/api/v1/tickets/{ticket_id}/messages",
        headers=owner_headers,
        json={"body": "We refreshed your reset link, please try again.", "is_internal_note": False},
    )
    assert reply_resp.status_code == 201

    # 5. Customer views ticket -> MUST NOT see internal note
    cust_view = await client.get(f"/api/v1/tickets/{ticket_id}", headers=cust_headers)
    assert cust_view.status_code == 200
    bodies = [m["body"] for m in cust_view.json()["messages"]]
    assert "Internal check: reset token TTL looks misconfigured." not in bodies
    assert "We refreshed your reset link, please try again." in bodies

    # 6. Resolve -> Reopen -> Resolve -> Submit CSAT
    res_resp = await client.patch(f"/api/v1/tickets/{ticket_id}", headers=owner_headers, json={"status": "resolved"})
    assert res_resp.json()["status"] == "resolved"

    reopen_resp = await client.post(f"/api/v1/tickets/{ticket_id}/reopen", headers=cust_headers)
    assert reopen_resp.status_code == 200
    assert reopen_resp.json()["status"] == "open"
    assert reopen_resp.json()["reopened_count"] == 1

    await client.patch(f"/api/v1/tickets/{ticket_id}", headers=owner_headers, json={"status": "resolved"})
    fb_resp = await client.post(
        f"/api/v1/tickets/{ticket_id}/feedback",
        headers=cust_headers,
        json={"rating": 5, "comment": "Very fast help!"},
    )
    assert fb_resp.status_code == 200
    assert fb_resp.json()["rating"] == 5


@pytest.mark.asyncio
async def test_attachment_magic_byte_validation(client: AsyncClient) -> None:
    org = (
        await client.post(
            "/api/v1/auth/register",
            json={
                "organization_name": "SafeFiles",
                "organization_slug": "safefiles",
                "full_name": "Owner",
                "email": "owner@safefiles.example.com",
                "password": "Password!123",
            },
        )
    ).json()
    headers = {"Authorization": f"Bearer {org['access_token']}"}
    t = (
        await client.post(
            "/api/v1/tickets",
            headers=headers,
            json={"subject": "Upload test", "description": "Testing file upload validation."},
        )
    ).json()

    # Spoofed PDF (invalid magic bytes) must be rejected
    bad = await client.post(
        f"/api/v1/tickets/{t['id']}/attachments",
        headers=headers,
        files={"file": ("malware.pdf", b"#!/bin/sh\nrm -rf /", "application/pdf")},
    )
    assert bad.status_code == 400
    assert bad.json()["error"]["code"] == "INVALID_FILE_SIGNATURE"

    # Valid TXT attachment succeeds and can be downloaded
    good = await client.post(
        f"/api/v1/tickets/{t['id']}/attachments",
        headers=headers,
        files={"file": ("error-log.txt", b"HTTP 500 trace line 1", "text/plain")},
    )
    assert good.status_code == 201
    att_id = good.json()["id"]
    dl = await client.get(f"/api/v1/tickets/{t['id']}/attachments/{att_id}/download", headers=headers)
    assert dl.status_code == 200
    assert b"HTTP 500" in dl.content
