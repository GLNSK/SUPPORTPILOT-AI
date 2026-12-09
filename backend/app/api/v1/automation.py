"""Smart Automation Engine rules and execution logs endpoints."""

from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import AuthContext, require_roles
from app.core.database import get_db
from app.core.exceptions import AppException
from app.core.permissions import RoleName
from app.models import AutomationExecution, AutomationRule
from app.schemas.domain import AutomationRuleCreate, AutomationRuleUpdate

router = APIRouter(prefix="/automation", tags=["Automation Engine"])


def _rule_out(rule: AutomationRule) -> dict:
    return {
        "id": str(rule.id),
        "name": rule.name,
        "description": rule.description,
        "trigger_event": rule.trigger_event,
        "conditions_json": rule.conditions_json,
        "actions_json": rule.actions_json,
        "priority_order": rule.priority_order,
        "is_active": rule.is_active,
        "created_at": rule.created_at.isoformat(),
    }


@router.get("/rules")
async def list_rules(
    ctx: AuthContext = Depends(require_roles(RoleName.ORG_OWNER.value, RoleName.SUPPORT_MANAGER.value)),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    rows = (
        await db.execute(
            select(AutomationRule)
            .where(AutomationRule.organization_id == ctx.organization_id)
            .order_by(AutomationRule.priority_order.asc(), AutomationRule.created_at.desc())
        )
    ).scalars().all()
    return [_rule_out(r) for r in rows]


@router.post("/rules", status_code=status.HTTP_201_CREATED)
async def create_rule(
    payload: AutomationRuleCreate,
    ctx: AuthContext = Depends(require_roles(RoleName.ORG_OWNER.value, RoleName.SUPPORT_MANAGER.value)),
    db: AsyncSession = Depends(get_db),
) -> dict:
    rule = AutomationRule(
        organization_id=ctx.organization_id,
        created_by_user_id=ctx.user.id,
        name=payload.name.strip(),
        description=payload.description,
        trigger_event=payload.trigger_event,
        conditions_json=payload.conditions_json,
        actions_json=payload.actions_json,
        priority_order=payload.priority_order,
        is_active=payload.is_active,
    )
    db.add(rule)
    await db.commit()
    await db.refresh(rule)
    return _rule_out(rule)


@router.patch("/rules/{rule_id}")
async def update_rule(
    rule_id: UUID,
    payload: AutomationRuleUpdate,
    ctx: AuthContext = Depends(require_roles(RoleName.ORG_OWNER.value, RoleName.SUPPORT_MANAGER.value)),
    db: AsyncSession = Depends(get_db),
) -> dict:
    rule = (
        await db.execute(
            select(AutomationRule).where(
                AutomationRule.id == rule_id,
                AutomationRule.organization_id == ctx.organization_id,
            )
        )
    ).scalar_one_or_none()
    if rule is None:
        raise AppException(status.HTTP_404_NOT_FOUND, "RULE_NOT_FOUND", "Automation rule not found")

    if payload.name is not None:
        rule.name = payload.name.strip()
    if payload.description is not None:
        rule.description = payload.description
    if payload.conditions_json is not None:
        rule.conditions_json = payload.conditions_json
    if payload.actions_json is not None:
        rule.actions_json = payload.actions_json
    if payload.priority_order is not None:
        rule.priority_order = payload.priority_order
    if payload.is_active is not None:
        rule.is_active = payload.is_active

    await db.commit()
    await db.refresh(rule)
    return _rule_out(rule)


@router.delete("/rules/{rule_id}")
async def delete_rule(
    rule_id: UUID,
    ctx: AuthContext = Depends(require_roles(RoleName.ORG_OWNER.value, RoleName.SUPPORT_MANAGER.value)),
    db: AsyncSession = Depends(get_db),
) -> dict:
    rule = (
        await db.execute(
            select(AutomationRule).where(
                AutomationRule.id == rule_id,
                AutomationRule.organization_id == ctx.organization_id,
            )
        )
    ).scalar_one_or_none()
    if rule is None:
        raise AppException(status.HTTP_404_NOT_FOUND, "RULE_NOT_FOUND", "Automation rule not found")
    await db.delete(rule)
    await db.commit()
    return {"deleted": True}


@router.get("/executions")
async def list_executions(
    ctx: AuthContext = Depends(require_roles(RoleName.ORG_OWNER.value, RoleName.SUPPORT_MANAGER.value)),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    rows = (
        await db.execute(
            select(AutomationExecution, AutomationRule.name)
            .join(AutomationRule, AutomationExecution.rule_id == AutomationRule.id)
            .where(AutomationExecution.organization_id == ctx.organization_id)
            .order_by(AutomationExecution.created_at.desc())
            .limit(100)
        )
    ).all()
    return [
        {
            "id": str(ex.id),
            "rule_id": str(ex.rule_id),
            "rule_name": rname,
            "ticket_id": str(ex.ticket_id),
            "status": ex.status,
            "actions_taken": ex.actions_taken_json,
            "error_message": ex.error_message,
            "execution_ms": ex.execution_ms,
            "created_at": ex.created_at.isoformat(),
        }
        for ex, rname in rows
    ]
