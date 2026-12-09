"""Phase 10 & 11 tests: Plan entitlements, Razorpay HMAC webhook verification, API key ingest, and Super Admin."""

import hashlib
import hmac
import json

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_password
from app.models import User


@pytest.mark.asyncio
async def test_plan_limits_razorpay_checkout_and_webhook(client: AsyncClient) -> None:
    org = (
        await client.post(
            "/api/v1/auth/register",
            json={
                "organization_name": "PayCo",
                "organization_slug": "payco",
                "full_name": "Owner",
                "email": "owner@payco.example.com",
                "password": "Password!123",
            },
        )
    ).json()
    headers = {"Authorization": f"Bearer {org['access_token']}"}

    # Free plan allows 2 active members (owner is #1). Invite #2 succeeds, #3 hits 402 PLAN_AGENT_LIMIT_REACHED
    inv1 = await client.post(
        "/api/v1/users/team/invite",
        headers=headers,
        json={"email": "a1@payco.example.com", "full_name": "A1", "role_name": "support_agent"},
    )
    assert inv1.status_code == 201

    inv2 = await client.post(
        "/api/v1/users/team/invite",
        headers=headers,
        json={"email": "a2@payco.example.com", "full_name": "A2", "role_name": "support_agent"},
    )
    assert inv2.status_code == 402
    assert inv2.json()["error"]["code"] == "PLAN_AGENT_LIMIT_REACHED"

    # Checkout Pro plan
    checkout = (
        await client.post(
            "/api/v1/subscriptions/checkout",
            headers=headers,
            json={"plan_code": "pro", "billing_cycle": "monthly"},
        )
    ).json()
    order_id = checkout["order_id"]

    # Invalid webhook signature must fail 401
    webhook_body = json.dumps({
        "event": "payment.captured",
        "payload": {"payment": {"entity": {"id": "pay_test_123", "order_id": order_id, "notes": {"plan_code": "pro"}}}},
    }).encode("utf-8")

    bad_wh = await client.post(
        "/api/v1/subscriptions/webhooks/razorpay",
        content=webhook_body,
        headers={"X-Razorpay-Signature": "bad_sig"},
    )
    assert bad_wh.status_code == 401

    # Valid HMAC-SHA256 webhook activates Pro plan
    sig = hmac.new(b"test-razorpay-webhook-secret", webhook_body, hashlib.sha256).hexdigest()
    good_wh = await client.post(
        "/api/v1/subscriptions/webhooks/razorpay",
        content=webhook_body,
        headers={"X-Razorpay-Signature": sig},
    )
    assert good_wh.status_code == 200

    sub_after = (await client.get("/api/v1/subscriptions/current", headers=headers)).json()
    assert sub_after["plan"]["code"] == "pro"

    # Now invite #3 succeeds!
    inv2_retry = await client.post(
        "/api/v1/users/team/invite",
        headers=headers,
        json={"email": "a2@payco.example.com", "full_name": "A2", "role_name": "support_agent"},
    )
    assert inv2_retry.status_code == 201


@pytest.mark.asyncio
async def test_public_api_key_inbound_ticket_and_super_admin(client: AsyncClient, db_session: AsyncSession) -> None:
    org = (
        await client.post(
            "/api/v1/auth/register",
            json={
                "organization_name": "ApiCo",
                "organization_slug": "apico",
                "full_name": "Owner",
                "email": "owner@apico.example.com",
                "password": "Password!123",
            },
        )
    ).json()
    headers = {"Authorization": f"Bearer {org['access_token']}"}

    # Initially unconfigured integrations show not_configured
    integs = (await client.get("/api/v1/integrations", headers=headers)).json()
    assert all(i["status"] == "not_configured" for i in integs)

    # Generate Public API key
    key_resp = (
        await client.post(
            "/api/v1/integrations",
            headers=headers,
            json={"type": "public_api_key", "name": "Storefront API", "config": {}, "is_active": True},
        )
    ).json()
    api_key = key_resp["generated_api_key"]
    assert api_key.startswith("sp_live_")

    # External system creates a ticket via X-API-Key
    inbound = await client.post(
        "/api/v1/integrations/inbound/ticket",
        headers={"X-API-Key": api_key},
        json={
            "subject": "Order webhook failed",
            "description": "API returned 500 during checkout.",
            "priority": "high",
            "customer_email": "shopper@external.example.com",
        },
    )
    assert inbound.status_code == 201
    assert inbound.json()["ticket_number"] == "SP-1001"

    # Seed Super Admin and verify health + org list
    admin = User(
        email="super@supportpilot.ai",
        password_hash=hash_password("SuperAdmin!123"),
        full_name="Platform Admin",
        is_platform_admin=True,
        is_active=True,
    )
    db_session.add(admin)
    await db_session.commit()

    admin_login = (
        await client.post(
            "/api/v1/auth/login",
            json={"email": "super@supportpilot.ai", "password": "SuperAdmin!123"},
        )
    ).json()
    admin_headers = {"Authorization": f"Bearer {admin_login['access_token']}"}

    health = (await client.get("/api/v1/admin/health", headers=admin_headers)).json()
    assert health["database"] == "healthy"
    assert health["total_organizations"] >= 1
