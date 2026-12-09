"""Rule-based smart automation engine with condition evaluator, actions, and audit execution logs."""

import time
from typing import Any, Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.permissions import RoleName
from app.models import (
    AIPrediction,
    AutomationExecution,
    AutomationRule,
    Notification,
    OrganizationMember,
    Role,
    Tag,
    Ticket,
    TicketAssignment,
    TicketTag,
)


def _match_condition(context: dict[str, Any], cond: dict[str, Any]) -> bool:
    field = cond.get("field", "")
    op = cond.get("operator", "equals")
    expected = cond.get("value")
    actual = context.get(field)

    if op == "equals":
        return str(actual).lower() == str(expected).lower() if actual is not None else False
    if op == "not_equals":
        return str(actual).lower() != str(expected).lower() if actual is not None else True
    if op == "contains":
        return str(expected).lower() in str(actual or "").lower()
    if op == "in":
        if isinstance(expected, list):
            return str(actual).lower() in [str(x).lower() for x in expected]
        return False
    if op == "lt":
        try:
            return float(actual) < float(expected)
        except (TypeError, ValueError):
            return False
    if op == "lte":
        try:
            return float(actual) <= float(expected)
        except (TypeError, ValueError):
            return False
    if op == "gt":
        try:
            return float(actual) > float(expected)
        except (TypeError, ValueError):
            return False
    if op == "gte":
        try:
            return float(actual) >= float(expected)
        except (TypeError, ValueError):
            return False
    if op == "is_true":
        return bool(actual) is True
    if op == "is_false":
        return bool(actual) is False
    return False


def evaluate_conditions(context: dict[str, Any], conditions_json: dict[str, Any]) -> bool:
    """Evaluate AND/OR condition tree against ticket + AI context."""
    if not conditions_json:
        return True
    logic = conditions_json.get("logic", "AND").upper()
    rules = conditions_json.get("rules", [])
    if not rules:
        return True
    results = [_match_condition(context, r) for r in rules]
    return all(results) if logic == "AND" else any(results)


async def evaluate_automation_rules(
    session: AsyncSession,
    ticket: Ticket,
    trigger_event: str,
    prediction: Optional[AIPrediction] = None,
    depth: int = 0,
) -> list[AutomationExecution]:
    """Run all active rules for an organization matching the trigger event."""
    if depth >= 3:
        return []

    rules = (
        await session.execute(
            select(AutomationRule)
            .where(
                AutomationRule.organization_id == ticket.organization_id,
                AutomationRule.trigger_event == trigger_event,
                AutomationRule.is_active.is_(True),
            )
            .order_by(AutomationRule.priority_order.asc())
        )
    ).scalars().all()

    if not rules:
        return []

    context: dict[str, Any] = {
        "ticket_id": str(ticket.id),
        "status": ticket.status,
        "priority": ticket.priority,
        "source": ticket.source,
        "is_escalated": ticket.is_escalated,
        "sla_breached": ticket.sla_breached,
        "subject": ticket.subject,
        "description": ticket.description,
        "category": prediction.predicted_category if prediction else None,
        "predicted_category": prediction.predicted_category if prediction else None,
        "predicted_intent": prediction.predicted_intent if prediction else None,
        "sentiment": prediction.sentiment if prediction else None,
        "urgency_score": prediction.urgency_score if prediction else None,
        "recommended_priority": prediction.recommended_priority if prediction else None,
        "ai_confidence": prediction.confidence_score if prediction else None,
    }

    executions: list[AutomationExecution] = []
    for rule in rules:
        start = time.perf_counter()
        try:
            matched = evaluate_conditions(context, rule.conditions_json or {})
            if not matched:
                exec_log = AutomationExecution(
                    organization_id=ticket.organization_id,
                    rule_id=rule.id,
                    ticket_id=ticket.id,
                    status="skipped",
                    matched_conditions_json={"matched": False},
                    actions_taken_json=[],
                    execution_ms=int((time.perf_counter() - start) * 1000),
                )
                session.add(exec_log)
                executions.append(exec_log)
                continue

            actions_taken: list[dict[str, Any]] = []
            for action in rule.actions_json or []:
                act_type = action.get("type")
                params = action.get("params", {})

                if act_type == "assign_team":
                    team_name = params.get("team_name")
                    member = (
                        await session.execute(
                            select(OrganizationMember).where(
                                OrganizationMember.organization_id == ticket.organization_id,
                                OrganizationMember.team_name == team_name,
                                OrganizationMember.status == "active",
                            )
                        )
                    ).scalars().first()
                    if member:
                        ticket.assigned_agent_id = member.id
                        session.add(
                            TicketAssignment(
                                organization_id=ticket.organization_id,
                                ticket_id=ticket.id,
                                assigned_to_member_id=member.id,
                                assignment_source="automation",
                                reason=f"Rule: {rule.name}",
                            )
                        )
                        actions_taken.append({"type": act_type, "assigned_member_id": str(member.id)})

                elif act_type == "set_priority":
                    new_prio = params.get("priority")
                    if new_prio in {"low", "medium", "high", "critical"}:
                        ticket.priority = new_prio
                        actions_taken.append({"type": act_type, "priority": new_prio})

                elif act_type == "escalate":
                    ticket.is_escalated = True
                    actions_taken.append({"type": act_type, "escalated": True})

                elif act_type == "flag_human_review":
                    tag_name = params.get("tag", "needs-human-review")
                    tag = (
                        await session.execute(
                            select(Tag).where(
                                Tag.organization_id == ticket.organization_id,
                                Tag.name == tag_name,
                            )
                        )
                    ).scalar_one_or_none()
                    if tag is None:
                        tag = Tag(organization_id=ticket.organization_id, name=tag_name, color_hex="#7C3AED")
                        session.add(tag)
                        await session.flush()
                    existing_tt = (
                        await session.execute(
                            select(TicketTag).where(
                                TicketTag.ticket_id == ticket.id,
                                TicketTag.tag_id == tag.id,
                            )
                        )
                    ).scalar_one_or_none()
                    if existing_tt is None:
                        session.add(TicketTag(ticket_id=ticket.id, tag_id=tag.id, organization_id=ticket.organization_id))
                    actions_taken.append({"type": act_type, "tag": tag_name})

                elif act_type == "notify_role":
                    role_name = params.get("role", RoleName.SUPPORT_MANAGER.value)
                    message = params.get("message") or f"Automation '{rule.name}' triggered for {ticket.ticket_number}"
                    recipients = (
                        await session.execute(
                            select(OrganizationMember)
                            .join(Role, OrganizationMember.role_id == Role.id)
                            .where(
                                OrganizationMember.organization_id == ticket.organization_id,
                                OrganizationMember.status == "active",
                                Role.name == role_name,
                            )
                        )
                    ).scalars().all()
                    for member in recipients:
                        session.add(
                            Notification(
                                organization_id=ticket.organization_id,
                                recipient_user_id=member.user_id,
                                ticket_id=ticket.id,
                                type="escalation" if "escalat" in message.lower() else "automation_alert",
                                channel="in_app",
                                title=f"Alert: {ticket.ticket_number}",
                                message=message,
                            )
                        )
                    actions_taken.append({"type": act_type, "notified_count": len(recipients)})

                elif act_type == "add_tag":
                    tag_name = params.get("tag", "automated")
                    tag = (
                        await session.execute(
                            select(Tag).where(
                                Tag.organization_id == ticket.organization_id,
                                Tag.name == tag_name,
                            )
                        )
                    ).scalar_one_or_none()
                    if tag is None:
                        tag = Tag(organization_id=ticket.organization_id, name=tag_name, color_hex="#6D28D9")
                        session.add(tag)
                        await session.flush()
                    existing_tt = (
                        await session.execute(
                            select(TicketTag).where(
                                TicketTag.ticket_id == ticket.id,
                                TicketTag.tag_id == tag.id,
                            )
                        )
                    ).scalar_one_or_none()
                    if existing_tt is None:
                        session.add(TicketTag(ticket_id=ticket.id, tag_id=tag.id, organization_id=ticket.organization_id))
                    actions_taken.append({"type": act_type, "tag": tag_name})

            exec_log = AutomationExecution(
                organization_id=ticket.organization_id,
                rule_id=rule.id,
                ticket_id=ticket.id,
                status="matched_executed",
                matched_conditions_json={"matched": True, "context_snapshot": {k: v for k, v in context.items() if k != "description"}},
                actions_taken_json=actions_taken,
                execution_ms=int((time.perf_counter() - start) * 1000),
            )
            session.add(exec_log)
            executions.append(exec_log)
        except Exception as exc:
            exec_log = AutomationExecution(
                organization_id=ticket.organization_id,
                rule_id=rule.id,
                ticket_id=ticket.id,
                status="failed",
                matched_conditions_json={},
                actions_taken_json=[],
                error_message=str(exc),
                execution_ms=int((time.perf_counter() - start) * 1000),
            )
            session.add(exec_log)
            executions.append(exec_log)

    await session.flush()
    return executions
