"""Platform Super Admin endpoints: organizations, health, platform metrics, and AI config."""

from uuid import UUID

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import AuthContext, require_roles
from app.core.config import get_settings
from app.core.database import get_db
from app.core.exceptions import AppException
from app.core.permissions import RoleName
from app.models import Organization, OrganizationMember, Subscription, SubscriptionPlan, Ticket, UsageRecord

router = APIRouter(prefix="/admin", tags=["Platform Super Admin"])

_RUNTIME_AI_CONFIG: dict = {}


class OrgStatusPatch(BaseModel):
    status: str


class AIConfigPatch(BaseModel):
    llm_provider: str
    llm_model: str
    ai_confidence_threshold: float


@router.get("/organizations")
async def list_all_organizations(
    _: AuthContext = Depends(require_roles(RoleName.SUPER_ADMIN.value)),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    orgs = (await db.execute(select(Organization).order_by(Organization.created_at.desc()))).scalars().all()
    items = []
    for org in orgs:
        member_count = (
            await db.execute(select(func.count(OrganizationMember.id)).where(OrganizationMember.organization_id == org.id))
        ).scalar_one()
        ticket_count = (
            await db.execute(select(func.count(Ticket.id)).where(Ticket.organization_id == org.id))
        ).scalar_one()
        sub_row = (
            await db.execute(
                select(Subscription, SubscriptionPlan)
                .join(SubscriptionPlan, Subscription.plan_id == SubscriptionPlan.id)
                .where(Subscription.organization_id == org.id)
            )
        ).first()
        plan_name = sub_row[1].name if sub_row else "Free"
        items.append(
            {
                "id": str(org.id),
                "name": org.name,
                "slug": org.slug,
                "status": org.status,
                "plan": plan_name,
                "member_count": int(member_count or 0),
                "ticket_count": int(ticket_count or 0),
                "created_at": org.created_at.isoformat(),
            }
        )
    return items


@router.patch("/organizations/{org_id}/status")
async def update_org_status(
    org_id: UUID,
    payload: OrgStatusPatch,
    _: AuthContext = Depends(require_roles(RoleName.SUPER_ADMIN.value)),
    db: AsyncSession = Depends(get_db),
) -> dict:
    if payload.status not in {"active", "suspended", "trial"}:
        raise AppException(status.HTTP_400_BAD_REQUEST, "INVALID_STATUS", "Invalid organization status")
    org = (await db.execute(select(Organization).where(Organization.id == org_id))).scalar_one_or_none()
    if org is None:
        raise AppException(status.HTTP_404_NOT_FOUND, "ORG_NOT_FOUND", "Organization not found")
    org.status = payload.status
    await db.commit()
    return {"id": str(org.id), "status": org.status}


@router.get("/health")
async def get_platform_health(
    _: AuthContext = Depends(require_roles(RoleName.SUPER_ADMIN.value)),
    db: AsyncSession = Depends(get_db),
) -> dict:
    db_ok = True
    try:
        await db.execute(text("SELECT 1"))
    except Exception:
        db_ok = False

    total_orgs = (await db.execute(select(func.count(Organization.id)))).scalar_one()
    total_tickets = (await db.execute(select(func.count(Ticket.id)))).scalar_one()
    total_ai_tokens = (await db.execute(select(func.coalesce(func.sum(UsageRecord.ai_tokens_used), 0)))).scalar_one()

    return {
        "database": "healthy" if db_ok else "degraded",
        "total_organizations": int(total_orgs or 0),
        "total_tickets_platform": int(total_tickets or 0),
        "total_ai_tokens_used": int(total_ai_tokens or 0),
    }


@router.get("/ai-config")
async def get_ai_config(
    _: AuthContext = Depends(require_roles(RoleName.SUPER_ADMIN.value)),
) -> dict:
    settings = get_settings()
    return {
        "llm_provider": _RUNTIME_AI_CONFIG.get("llm_provider", settings.llm_provider),
        "llm_model": _RUNTIME_AI_CONFIG.get("llm_model", settings.llm_model),
        "ai_confidence_threshold": _RUNTIME_AI_CONFIG.get("ai_confidence_threshold", settings.ai_confidence_threshold),
        "api_key_configured": bool(settings.llm_api_key),
    }


@router.patch("/ai-config")
async def update_ai_config(
    payload: AIConfigPatch,
    _: AuthContext = Depends(require_roles(RoleName.SUPER_ADMIN.value)),
) -> dict:
    _RUNTIME_AI_CONFIG["llm_provider"] = payload.llm_provider
    _RUNTIME_AI_CONFIG["llm_model"] = payload.llm_model
    _RUNTIME_AI_CONFIG["ai_confidence_threshold"] = payload.ai_confidence_threshold
    return await get_ai_config()
