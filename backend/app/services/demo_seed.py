"""Optional CLI demo seed script (run manually via: python -m app.services.demo_seed)."""

import asyncio
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.core.database import AsyncSessionLocal, engine
from app.core.permissions import RoleName
from app.core.security import hash_password
from app.models import (
    AutomationRule,
    Base,
    Category,
    Customer,
    KnowledgeArticle,
    Organization,
    OrganizationMember,
    Role,
    Subscription,
    SubscriptionPlan,
    Ticket,
    TicketMessage,
    User,
)
from app.services.ai_engine import run_ticket_ai_pipeline
from app.services.automation import evaluate_automation_rules
from app.services.knowledge import index_knowledge_article
from app.services.seed import ensure_system_seed
from app.services.sla import ensure_default_sla_policies, resolve_sla_deadlines


async def seed_demo() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with AsyncSessionLocal() as session:
        await ensure_system_seed(session)

        # Platform Super Admin
        super_admin = (
            await session.execute(select(User).where(User.email == "admin@supportpilot.example.com"))
        ).scalar_one_or_none()
        if super_admin is None:
            session.add(
                User(
                    email="admin@supportpilot.example.com",
                    password_hash=hash_password("Admin@12345"),
                    full_name="Platform Super Admin",
                    is_platform_admin=True,
                    is_active=True,
                )
            )

        existing_org = (
            await session.execute(select(Organization).where(Organization.slug == "nova-commerce"))
        ).scalar_one_or_none()
        if existing_org is not None:
            await session.commit()
            print("Demo data already seeded.")
            return

        org = Organization(
            name="NovaCommerce",
            slug="nova-commerce",
            domain="support.novacommerce.example.com",
            status="active",
            settings_json={"ai_tone": "professional, empathetic, and concise", "ai_confidence_threshold": 0.70},
        )
        session.add(org)
        await session.flush()

        owner_user = User(
            email="owner@novacommerce.example.com",
            password_hash=hash_password("Owner@12345"),
            full_name="Ananya Rao",
            is_active=True,
        )
        agent_user = User(
            email="agent@novacommerce.example.com",
            password_hash=hash_password("Agent@12345"),
            full_name="Rohan Kapoor",
            is_active=True,
        )
        cust_user = User(
            email="customer@novacommerce.example.com",
            password_hash=hash_password("Customer@12345"),
            full_name="Meera Nair",
            is_active=True,
        )
        session.add_all([owner_user, agent_user, cust_user])
        await session.flush()

        roles = {r.name: r for r in (await session.execute(select(Role))).scalars().all()}
        session.add(
            OrganizationMember(
                organization_id=org.id,
                user_id=owner_user.id,
                role_id=roles[RoleName.ORG_OWNER.value].id,
                team_name="Leadership",
                status="active",
            )
        )
        agent_member = OrganizationMember(
            organization_id=org.id,
            user_id=agent_user.id,
            role_id=roles[RoleName.SUPPORT_AGENT.value].id,
            team_name="Billing",
            status="active",
        )
        session.add(agent_member)

        pro_plan = (await session.execute(select(SubscriptionPlan).where(SubscriptionPlan.code == "pro"))).scalar_one()
        now = datetime.now(timezone.utc)
        session.add(
            Subscription(
                organization_id=org.id,
                plan_id=pro_plan.id,
                status="active",
                billing_cycle="monthly",
                current_period_start=now,
                current_period_end=now + timedelta(days=30),
            )
        )

        for cname in ["Billing & Refunds", "Payments", "Authentication", "Technical Support", "Shipping & Delivery"]:
            session.add(Category(organization_id=org.id, name=cname))
        await ensure_default_sla_policies(session, org.id)

        customer = Customer(
            organization_id=org.id,
            user_id=cust_user.id,
            email=cust_user.email,
            full_name=cust_user.full_name,
        )
        session.add(customer)
        await session.flush()

        kb1 = KnowledgeArticle(
            organization_id=org.id,
            author_user_id=owner_user.id,
            title="Duplicate UPI & Card Charge Refund Policy",
            slug="duplicate-upi-card-refund-policy",
            content_markdown=(
                "If a customer is charged twice on UPI or credit card, verify both Razorpay transaction IDs. "
                "Duplicate authorizations reverse automatically within 3-5 business days; otherwise initiate a manual refund after manager approval."
            ),
            status="published",
            is_public=True,
            is_ai_approved=True,
        )
        kb2 = KnowledgeArticle(
            organization_id=org.id,
            author_user_id=owner_user.id,
            title="Password Reset & SSO Troubleshooting",
            slug="password-reset-sso-troubleshooting",
            content_markdown=(
                "Password reset links expire after 15 minutes. Ask customers to request a fresh reset link and clear browser cookies if SSO loops."
            ),
            status="published",
            is_public=True,
            is_ai_approved=True,
        )
        session.add_all([kb1, kb2])
        await session.flush()
        await index_knowledge_article(session, kb1)
        await index_knowledge_article(session, kb2)

        session.add(
            AutomationRule(
                organization_id=org.id,
                created_by_user_id=owner_user.id,
                name="Route Payments to Billing Team",
                trigger_event="ai_predicted",
                conditions_json={"logic": "AND", "rules": [{"field": "predicted_category", "operator": "equals", "value": "Payments"}]},
                actions_json=[{"type": "assign_team", "params": {"team_name": "Billing"}}],
                is_active=True,
            )
        )

        policy_id, frt_due, res_due = await resolve_sla_deadlines(session, org.id, "high")
        t1 = Ticket(
            organization_id=org.id,
            ticket_number="SP-1001",
            customer_id=customer.id,
            sla_policy_id=policy_id,
            subject="Charged twice via UPI at checkout",
            description="My UPI payment succeeded twice for order #NC-4421 and I need help verifying the duplicate charge.",
            status="open",
            priority="high",
            source="portal",
            first_response_due_at=frt_due,
            resolution_due_at=res_due,
        )
        session.add(t1)
        await session.flush()
        session.add(
            TicketMessage(
                organization_id=org.id,
                ticket_id=t1.id,
                sender_type="customer",
                sender_user_id=cust_user.id,
                body=t1.description,
                is_internal_note=False,
            )
        )
        pred, _ = await run_ticket_ai_pipeline(session, t1, org)
        await evaluate_automation_rules(session, t1, "ai_predicted", prediction=pred)

        await session.commit()
        print("Demo seed complete! Accounts:")
        print("  Org Owner : owner@novacommerce.example.com / Owner@12345")
        print("  Agent     : agent@novacommerce.example.com / Agent@12345")
        print("  Customer  : customer@novacommerce.example.com / Customer@12345 (slug: nova-commerce)")
        print("  SuperAdmin: admin@supportpilot.example.com / Admin@12345")


if __name__ == "__main__":
    asyncio.run(seed_demo())
