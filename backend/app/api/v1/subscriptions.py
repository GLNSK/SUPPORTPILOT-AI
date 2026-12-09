"""SaaS subscription plans, usage metering, Razorpay sandbox checkout & verified webhooks."""

import json
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Header, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import AuthContext, require_roles
from app.core.config import get_settings
from app.core.database import get_db
from app.core.exceptions import AppException
from app.core.permissions import RoleName
from app.core.security import verify_hmac_sha256
from app.models import AuditLog, Payment, Subscription, SubscriptionPlan
from app.schemas.domain import CheckoutRequest, VerifyPaymentRequest
from app.services.billing import (
    create_razorpay_checkout_order,
    get_or_create_usage_record,
    get_org_subscription_with_plan,
    verify_and_capture_payment,
)

router = APIRouter(prefix="/subscriptions", tags=["Subscriptions & Billing"])


@router.get("/plans")
async def list_plans(db: AsyncSession = Depends(get_db)) -> list[dict]:
    plans = (
        await db.execute(
            select(SubscriptionPlan).where(SubscriptionPlan.is_active.is_(True)).order_by(SubscriptionPlan.price_monthly_inr.asc())
        )
    ).scalars().all()
    return [
        {
            "id": str(p.id),
            "code": p.code,
            "name": p.name,
            "price_monthly_inr": p.price_monthly_inr,
            "price_yearly_inr": p.price_yearly_inr,
            "limits": p.limits_json,
            "features": p.features_json,
        }
        for p in plans
    ]


@router.get("/current")
async def get_current_subscription(
    ctx: AuthContext = Depends(require_roles(RoleName.ORG_OWNER.value, RoleName.SUPPORT_MANAGER.value)),
    db: AsyncSession = Depends(get_db),
) -> dict:
    assert ctx.organization_id is not None
    sub, plan = await get_org_subscription_with_plan(db, ctx.organization_id)
    usage = await get_or_create_usage_record(db, ctx.organization_id)
    await db.commit()
    return {
        "subscription": {
            "id": str(sub.id),
            "status": sub.status,
            "billing_cycle": sub.billing_cycle,
            "provider": sub.provider,
            "current_period_start": sub.current_period_start.isoformat() if sub.current_period_start else None,
            "current_period_end": sub.current_period_end.isoformat() if sub.current_period_end else None,
        },
        "plan": {
            "code": plan.code,
            "name": plan.name,
            "price_monthly_inr": plan.price_monthly_inr,
            "limits": plan.limits_json,
            "features": plan.features_json,
        },
        "usage": {
            "period_month": usage.period_month.isoformat(),
            "tickets_created": usage.tickets_created,
            "ai_tokens_used": usage.ai_tokens_used,
            "ai_requests_count": usage.ai_requests_count,
        },
    }


@router.post("/checkout")
async def checkout_subscription(
    payload: CheckoutRequest,
    ctx: AuthContext = Depends(require_roles(RoleName.ORG_OWNER.value)),
    db: AsyncSession = Depends(get_db),
) -> dict:
    assert ctx.organization_id is not None
    order = await create_razorpay_checkout_order(db, ctx.organization_id, payload.plan_code, payload.billing_cycle)
    await db.commit()
    return order


@router.post("/verify")
async def verify_checkout(
    payload: VerifyPaymentRequest,
    ctx: AuthContext = Depends(require_roles(RoleName.ORG_OWNER.value)),
    db: AsyncSession = Depends(get_db),
) -> dict:
    assert ctx.organization_id is not None
    result = await verify_and_capture_payment(
        db,
        organization_id=ctx.organization_id,
        order_id=payload.order_id,
        payment_id=payload.payment_id,
        signature=payload.signature,
    )
    db.add(
        AuditLog(
            organization_id=ctx.organization_id,
            actor_user_id=ctx.user.id,
            action="billing.subscription_updated",
            resource_type="subscription",
            changes_json=result,
        )
    )
    await db.commit()
    return result


@router.post("/webhooks/razorpay")
async def razorpay_webhook(
    request: Request,
    x_razorpay_signature: str | None = Header(default=None, alias="X-Razorpay-Signature"),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Verify Razorpay webhook HMAC-SHA256 signature and reconcile payment capture events."""
    settings = get_settings()
    raw_body = await request.body()

    if not settings.razorpay_webhook_secret:
        raise AppException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "WEBHOOK_SECRET_NOT_CONFIGURED",
            "RAZORPAY_WEBHOOK_SECRET is not configured",
        )

    if not x_razorpay_signature or not verify_hmac_sha256(raw_body, x_razorpay_signature, settings.razorpay_webhook_secret):
        raise AppException(status.HTTP_401_UNAUTHORIZED, "INVALID_WEBHOOK_SIGNATURE", "Invalid Razorpay webhook signature")

    event_payload = json.loads(raw_body.decode("utf-8"))
    event_type = event_payload.get("event", "")
    if event_type == "payment.captured":
        entity = event_payload.get("payload", {}).get("payment", {}).get("entity", {})
        order_id = entity.get("order_id")
        payment_id = entity.get("id")
        if order_id:
            payment = (
                await db.execute(select(Payment).where(Payment.provider_order_id == order_id))
            ).scalar_one_or_none()
            if payment and payment.status != "captured":
                now = datetime.now(timezone.utc)
                payment.provider_payment_id = payment_id
                payment.status = "captured"
                payment.paid_at = now
                payment.raw_webhook_json = event_payload
                sub = (await db.execute(select(Subscription).where(Subscription.id == payment.subscription_id))).scalar_one()
                meta = payment.raw_webhook_json or {}
                plan_code = entity.get("notes", {}).get("plan_code") or meta.get("plan_code")
                if plan_code:
                    plan = (await db.execute(select(SubscriptionPlan).where(SubscriptionPlan.code == plan_code))).scalar_one_or_none()
                    if plan:
                        sub.plan_id = plan.id
                sub.status = "active"
                sub.current_period_start = now
                sub.current_period_end = now + timedelta(days=30)
                await db.commit()

    return {"status": "webhook_processed", "event": event_type}


@router.get("/payments")
async def list_payments(
    ctx: AuthContext = Depends(require_roles(RoleName.ORG_OWNER.value)),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    rows = (
        await db.execute(
            select(Payment)
            .where(Payment.organization_id == ctx.organization_id)
            .order_by(Payment.created_at.desc())
        )
    ).scalars().all()
    return [
        {
            "id": str(p.id),
            "order_id": p.provider_order_id,
            "payment_id": p.provider_payment_id,
            "amount_inr": round(p.amount_paise / 100, 2),
            "currency": p.currency,
            "status": p.status,
            "paid_at": p.paid_at.isoformat() if p.paid_at else None,
            "created_at": p.created_at.isoformat(),
        }
        for p in rows
    ]
