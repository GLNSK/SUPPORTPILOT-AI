"""Phase 3 tests: Health endpoint and database seed verification."""

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Role, SubscriptionPlan


@pytest.mark.asyncio
async def test_health_endpoint(client: AsyncClient) -> None:
    resp = await client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["service"] == "supportpilot-api"
    assert "X-Request-ID" in resp.headers
    assert resp.headers["X-Content-Type-Options"] == "nosniff"


@pytest.mark.asyncio
async def test_system_seed_roles_and_plans(db_session: AsyncSession) -> None:
    roles = (await db_session.execute(select(Role))).scalars().all()
    role_names = {r.name for r in roles}
    assert {"super_admin", "org_owner", "support_manager", "support_agent", "customer"} <= role_names

    plans = (await db_session.execute(select(SubscriptionPlan))).scalars().all()
    plan_codes = {p.code for p in plans}
    assert {"free", "starter", "pro", "business"} == plan_codes
