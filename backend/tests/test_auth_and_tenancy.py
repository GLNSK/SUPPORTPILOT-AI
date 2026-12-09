"""Phase 4 tests: Authentication, RBAC permissions, and strict multi-tenant isolation."""

import pytest
from httpx import AsyncClient


async def _register_org(client: AsyncClient, slug: str, email: str) -> dict:
    resp = await client.post(
        "/api/v1/auth/register",
        json={
            "organization_name": f"Org {slug}",
            "organization_slug": slug,
            "full_name": f"Owner {slug}",
            "email": email,
            "password": "StrongPassword!123",
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


@pytest.mark.asyncio
async def test_org_registration_login_and_rbac(client: AsyncClient) -> None:
    auth_data = await _register_org(client, "acme-corp", "owner@acme.example.com")
    token = auth_data["access_token"]
    assert auth_data["role"] == "org_owner"

    # Login succeeds
    login_resp = await client.post(
        "/api/v1/auth/login",
        json={"email": "owner@acme.example.com", "password": "StrongPassword!123"},
    )
    assert login_resp.status_code == 200
    assert login_resp.json()["organization"]["slug"] == "acme-corp"

    # Invite an agent
    invite_resp = await client.post(
        "/api/v1/users/team/invite",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "email": "agent@acme.example.com",
            "full_name": "Agent One",
            "role_name": "support_agent",
            "team_name": "Billing",
            "temporary_password": "AgentPassword!123",
        },
    )
    assert invite_resp.status_code == 201

    # Agent logs in and is blocked from billing & automation management
    agent_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "agent@acme.example.com", "password": "AgentPassword!123"},
    )
    agent_token = agent_login.json()["access_token"]

    billing_resp = await client.get(
        "/api/v1/subscriptions/current",
        headers={"Authorization": f"Bearer {agent_token}"},
    )
    assert billing_resp.status_code == 403


@pytest.mark.asyncio
async def test_strict_cross_tenant_isolation(client: AsyncClient) -> None:
    org_a = await _register_org(client, "alpha-org", "owner@alpha.example.com")
    org_b = await _register_org(client, "beta-org", "owner@beta.example.com")

    headers_a = {"Authorization": f"Bearer {org_a['access_token']}"}
    headers_b = {"Authorization": f"Bearer {org_b['access_token']}"}

    # Org A creates a ticket and a KB article
    t_resp = await client.post(
        "/api/v1/tickets",
        headers=headers_a,
        json={
            "subject": "Alpha confidential billing issue",
            "description": "Our internal invoice #9918 shows double charge.",
            "priority": "high",
            "customer_email": "buyer@alpha.example.com",
        },
    )
    assert t_resp.status_code == 201
    ticket_a_id = t_resp.json()["id"]

    # Org B attempts to read Org A's ticket -> 404 (not leaked)
    cross_get = await client.get(f"/api/v1/tickets/{ticket_a_id}", headers=headers_b)
    assert cross_get.status_code == 404

    # Org B attempts to spoof X-Organization-ID header -> 403 TENANT_FORBIDDEN
    spoof_resp = await client.get(
        "/api/v1/tickets",
        headers={
            "Authorization": f"Bearer {org_b['access_token']}",
            "X-Organization-ID": org_a["organization"]["id"],
        },
    )
    assert spoof_resp.status_code == 403
    assert spoof_resp.json()["error"]["code"] == "TENANT_FORBIDDEN"
