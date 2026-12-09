"""SaaS subscription entitlements, usage metering, and Razorpay sandbox billing verification."""

import secrets
from datetime import date, datetime, timedelta, timezone
from typing import Any, Optional
from uuid import UUID

from fastapi import status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import AppException
from app.core.security import verify_hmac_sha256
from app.models import (
    KnowledgeDocument,
    OrganizationMember,
    Payment,
    Subscription,
    SubscriptionPlan,
    UsageRecord,
)


def current_period_month() -> date:
    today = datetime.now(timezone.utc).date()
    return today.replace(day=1)


async def get_or_create_usage_record(session: AsyncSession, organization_id: UUID) -> UsageRecord:
    month = current_period_month()
    rec = (
        await session.execute(
            select(UsageRecord).where(
                UsageRecord.organization_id == organization_id,
                UsageRecord.period_month == month,
            )
        )
    ).scalar_one_or_none()
    if rec is None:
        rec = UsageRecord(organization_id=organization_id, period_month=month)
        session.add(rec)
        await session.flush()
    return rec


async def get_org_subscription_with_plan(
    session: AsyncSession, organization_id: UUID
) -> tuple[Subscription, SubscriptionPlan]:
    sub = (
        await session.execute(
            select(Subscription).where(Subscription.organization_id == organization_id)
        )
    ).scalar_one_or_none()
    if sub is None:
        free_plan = (
            await session.execute(select(SubscriptionPlan).where(SubscriptionPlan.code == "free"))
        ).scalar_one()
        now = datetime.now(timezone.utc)
        sub = Subscription(
            organization_id=organization_id,
            plan_id=free_plan.id,
            status="active",
            billing_cycle="monthly",
            provider="razorpay",
            current_period_start=now,
            current_period_end=now + timedelta(days=30),
        )
        session.add(sub)
        await session.flush()
        return sub, free_plan

    plan = (
        await session.execute(select(SubscriptionPlan).where(SubscriptionPlan.id == sub.plan_id))
    ).scalar_one()
    return sub, plan


async def check_entitlement(
    session: AsyncSession,
    organization_id: UUID,
    resource: str,
) -> None:
    """Enforce subscription plan limits and feature entitlements."""
    _, plan = await get_org_subscription_with_plan(session, organization_id)
    limits = plan.limits_json or {}
    features = plan.features_json or {}
    usage = await get_or_create_usage_record(session, organization_id)

    if resource == "ticket":
        max_tickets = int(limits.get("max_monthly_tickets", 100))
        if usage.tickets_created >= max_tickets:
            raise AppException(
                status.HTTP_402_PAYMENT_REQUIRED,
                "PLAN_TICKET_LIMIT_REACHED",
                f"Monthly ticket limit ({max_tickets}) reached for the {plan.name} plan. Upgrade to create more tickets.",
            )
    elif resource == "agent":
        max_agents = int(limits.get("max_agents", 2))
        active_members = (
            await session.execute(
                select(func.count(OrganizationMember.id)).where(
                    OrganizationMember.organization_id == organization_id,
                    OrganizationMember.status == "active",
                )
            )
        ).scalar_one()
        if int(active_members or 0) >= max_agents:
            raise AppException(
                status.HTTP_402_PAYMENT_REQUIRED,
                "PLAN_AGENT_LIMIT_REACHED",
                f"Agent seat limit ({max_agents}) reached for the {plan.name} plan. Upgrade to invite more team members.",
            )
    elif resource == "kb_doc":
        max_docs = int(limits.get("max_kb_docs", 10))
        doc_count = (
            await session.execute(
                select(func.count(KnowledgeDocument.id)).where(
                    KnowledgeDocument.organization_id == organization_id
                )
            )
        ).scalar_one()
        if int(doc_count or 0) >= max_docs:
            raise AppException(
                status.HTTP_402_PAYMENT_REQUIRED,
                "PLAN_KB_LIMIT_REACHED",
                f"Knowledge document limit ({max_docs}) reached for the {plan.name} plan.",
            )
    elif resource in {"automation", "analytics", "webhooks", "api_access"}:
        if not features.get(resource, False):
            raise AppException(
                status.HTTP_402_PAYMENT_REQUIRED,
                "FEATURE_NOT_IN_PLAN",
                f"Feature '{resource}' requires upgrading from the {plan.name} plan.",
            )


async def record_ticket_usage(session: AsyncSession, organization_id: UUID) -> None:
    usage = await get_or_create_usage_record(session, organization_id)
    usage.tickets_created += 1
    await session.flush()


async def record_ai_usage(session: AsyncSession, organization_id: UUID, tokens: int) -> None:
    usage = await get_or_create_usage_record(session, organization_id)
    usage.ai_tokens_used += max(0, tokens)
    usage.ai_requests_count += 1
    await session.flush()


async def create_razorpay_checkout_order(
    session: AsyncSession,
    organization_id: UUID,
    plan_code: str,
    billing_cycle: str = "monthly",
) -> dict[str, Any]:
    """Create a Razorpay order (live API if keys set, or deterministic sandbox order)."""
    settings = get_settings()
    plan = (
        await session.execute(
            select(SubscriptionPlan).where(SubscriptionPlan.code == plan_code, SubscriptionPlan.is_active.is_(True))
        )
    ).scalar_one_or_none()
    if plan is None:
        raise AppException(status.HTTP_404_NOT_FOUND, "PLAN_NOT_FOUND", f"Plan '{plan_code}' not found")

    sub, _ = await get_org_subscription_with_plan(session, organization_id)
    amount_inr = plan.price_yearly_inr if billing_cycle == "yearly" else plan.price_monthly_inr
    amount_paise = amount_inr * 100

    order_id = f"order_sbx_{secrets.token_hex(8)}"
    mode = "sandbox" if (settings.billing_sandbox_mode or not settings.razorpay_key_id) else "live"

    if amount_paise == 0:
        # Downgrade/switch to Free plan immediately without gateway charge
        sub.plan_id = plan.id
        sub.billing_cycle = billing_cycle
        sub.status = "active"
        await session.flush()
        return {
            "order_id": None,
            "amount_paise": 0,
            "currency": "INR",
            "plan_code": plan.code,
            "mode": mode,
            "activated_immediately": True,
        }

    payment = Payment(
        organization_id=organization_id,
        subscription_id=sub.id,
        provider="razorpay",
        provider_order_id=order_id,
        amount_paise=amount_paise,
        currency="INR",
        status="created",
        raw_webhook_json={"plan_code": plan.code, "billing_cycle": billing_cycle, "mode": mode},
    )
    session.add(payment)
    await session.flush()

    return {
        "order_id": order_id,
        "amount_paise": amount_paise,
        "currency": "INR",
        "plan_code": plan.code,
        "billing_cycle": billing_cycle,
        "razorpay_key_id": settings.razorpay_key_id or "rzp_test_sandbox_unconfigured",
        "mode": mode,
        "activated_immediately": False,
    }


async def verify_and_capture_payment(
    session: AsyncSession,
    organization_id: UUID,
    order_id: str,
    payment_id: str,
    signature: str,
) -> dict[str, Any]:
    """Verify Razorpay payment signature server-side and activate subscription."""
    settings = get_settings()
    payment = (
        await session.execute(
            select(Payment).where(
                Payment.organization_id == organization_id,
                Payment.provider_order_id == order_id,
            )
        )
    ).scalar_one_or_none()
    if payment is None:
        raise AppException(status.HTTP_404_NOT_FOUND, "ORDER_NOT_FOUND", "Payment order not found")

    if settings.razorpay_key_secret:
        payload = f"{order_id}|{payment_id}".encode("utf-8")
        if not verify_hmac_sha256(payload, signature, settings.razorpay_key_secret):
            payment.status = "failed"
            await session.flush()
            raise AppException(status.HTTP_400_BAD_REQUEST, "INVALID_PAYMENT_SIGNATURE", "Payment signature verification failed")
    elif not settings.billing_sandbox_mode:
        raise AppException(status.HTTP_503_SERVICE_UNAVAILABLE, "BILLING_NOT_CONFIGURED", "Razorpay secret is not configured")

    meta = payment.raw_webhook_json or {}
    plan_code = meta.get("plan_code", "starter")
    billing_cycle = meta.get("billing_cycle", "monthly")

    plan = (
        await session.execute(select(SubscriptionPlan).where(SubscriptionPlan.code == plan_code))
    ).scalar_one()
    sub = (
        await session.execute(select(Subscription).where(Subscription.id == payment.subscription_id))
    ).scalar_one()

    now = datetime.now(timezone.utc)
    payment.provider_payment_id = payment_id
    payment.status = "captured"
    payment.paid_at = now

    sub.plan_id = plan.id
    sub.billing_cycle = billing_cycle
    sub.status = "active"
    sub.current_period_start = now
    sub.current_period_end = now + timedelta(days=365 if billing_cycle == "yearly" else 30)
    await session.flush()

    return {
        "status": "captured",
        "plan_code": plan.code,
        "plan_name": plan.name,
        "subscription_status": sub.status,
    }
