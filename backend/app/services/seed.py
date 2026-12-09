"""Idempotent seeding for system RBAC roles, permissions, and SaaS subscription plans."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.permissions import ROLE_PERMISSIONS
from app.models import Permission, Role, RolePermission, SubscriptionPlan

DEFAULT_PLANS = [
    {
        "code": "free",
        "name": "Free",
        "price_monthly_inr": 0,
        "price_yearly_inr": 0,
        "limits_json": {
            "max_agents": 2,
            "max_monthly_tickets": 100,
            "max_kb_docs": 10,
            "max_ai_tokens": 50000,
        },
        "features_json": {
            "copilot": True,
            "automation": False,
            "analytics": False,
            "sla": False,
            "webhooks": False,
            "api_access": False,
        },
    },
    {
        "code": "starter",
        "name": "Starter",
        "price_monthly_inr": 1499,
        "price_yearly_inr": 14990,
        "limits_json": {
            "max_agents": 5,
            "max_monthly_tickets": 1000,
            "max_kb_docs": 50,
            "max_ai_tokens": 250000,
        },
        "features_json": {
            "copilot": True,
            "automation": True,
            "analytics": True,
            "sla": True,
            "webhooks": False,
            "api_access": False,
        },
    },
    {
        "code": "pro",
        "name": "Pro",
        "price_monthly_inr": 4999,
        "price_yearly_inr": 49990,
        "limits_json": {
            "max_agents": 25,
            "max_monthly_tickets": 10000,
            "max_kb_docs": 300,
            "max_ai_tokens": 1500000,
        },
        "features_json": {
            "copilot": True,
            "automation": True,
            "analytics": True,
            "sla": True,
            "webhooks": True,
            "api_access": True,
        },
    },
    {
        "code": "business",
        "name": "Business",
        "price_monthly_inr": 12999,
        "price_yearly_inr": 129990,
        "limits_json": {
            "max_agents": 100,
            "max_monthly_tickets": 100000,
            "max_kb_docs": 2000,
            "max_ai_tokens": 10000000,
        },
        "features_json": {
            "copilot": True,
            "automation": True,
            "analytics": True,
            "sla": True,
            "webhooks": True,
            "api_access": True,
            "priority_support": True,
        },
    },
]


async def ensure_system_seed(session: AsyncSession) -> None:
    """Seed system roles, permissions, and subscription plans idempotently."""
    existing_perms = {
        p.code: p for p in (await session.execute(select(Permission))).scalars().all()
    }
    all_perm_codes = {code for perms in ROLE_PERMISSIONS.values() for code in perms}
    for code in sorted(all_perm_codes):
        if code not in existing_perms:
            perm = Permission(code=code, description=f"Permission {code}")
            session.add(perm)
            existing_perms[code] = perm
    await session.flush()

    existing_roles = {
        r.name: r for r in (await session.execute(select(Role))).scalars().all()
    }
    for role_name, perm_codes in ROLE_PERMISSIONS.items():
        role = existing_roles.get(role_name)
        if role is None:
            role = Role(
                name=role_name,
                description=f"System role: {role_name}",
                is_system=True,
            )
            session.add(role)
            await session.flush()
            existing_roles[role_name] = role

        current_rp = {
            rp.permission_id
            for rp in (
                await session.execute(
                    select(RolePermission).where(RolePermission.role_id == role.id)
                )
            )
            .scalars()
            .all()
        }
        for code in perm_codes:
            perm = existing_perms[code]
            if perm.id not in current_rp:
                session.add(RolePermission(role_id=role.id, permission_id=perm.id))

    existing_plans = {
        p.code: p for p in (await session.execute(select(SubscriptionPlan))).scalars().all()
    }
    for plan_data in DEFAULT_PLANS:
        if plan_data["code"] not in existing_plans:
            session.add(SubscriptionPlan(**plan_data, is_active=True))

    await session.commit()
