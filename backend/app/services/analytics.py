"""Real-time SQL/ORM analytics computed strictly from actual application data."""

import csv
import io
from collections import Counter, defaultdict
from datetime import datetime, timezone
from typing import Any, Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    AIPrediction,
    AIResponseSuggestion,
    Category,
    CustomerFeedback,
    OrganizationMember,
    Ticket,
    User,
)


def _as_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


async def compute_organization_analytics(
    session: AsyncSession,
    organization_id: UUID,
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
) -> dict[str, Any]:
    """Compute genuine KPIs, distributions, and agent metrics from live database records."""
    stmt = select(Ticket).where(
        Ticket.organization_id == organization_id,
        Ticket.deleted_at.is_(None),
    )
    if start_date:
        stmt = stmt.where(Ticket.created_at >= start_date)
    if end_date:
        stmt = stmt.where(Ticket.created_at <= end_date)

    tickets = (await session.execute(stmt)).scalars().all()
    total_tickets = len(tickets)
    open_tickets = sum(1 for t in tickets if t.status in {"open", "in_progress", "pending"})
    resolved_tickets = sum(1 for t in tickets if t.status in {"resolved", "closed"})
    escalated_tickets = sum(1 for t in tickets if t.is_escalated)
    reopened_tickets = sum(1 for t in tickets if t.reopened_count > 0)
    sla_breached_count = sum(1 for t in tickets if t.sla_breached)

    frt_minutes: list[float] = []
    res_minutes: list[float] = []
    for t in tickets:
        created = _as_utc(t.created_at)
        first_resp = _as_utc(t.first_responded_at)
        resolved = _as_utc(t.resolved_at)
        if created and first_resp and first_resp >= created:
            frt_minutes.append((first_resp - created).total_seconds() / 60.0)
        if created and resolved and resolved >= created:
            res_minutes.append((resolved - created).total_seconds() / 60.0)

    avg_frt = round(sum(frt_minutes) / len(frt_minutes), 2) if frt_minutes else 0.0
    avg_res = round(sum(res_minutes) / len(res_minutes), 2) if res_minutes else 0.0
    sla_compliance = round(((total_tickets - sla_breached_count) / total_tickets) * 100.0, 2) if total_tickets else 100.0
    escalation_rate = round((escalated_tickets / total_tickets) * 100.0, 2) if total_tickets else 0.0
    reopened_pct = round((reopened_tickets / total_tickets) * 100.0, 2) if total_tickets else 0.0

    ticket_ids = [t.id for t in tickets]

    # CSAT from real CustomerFeedback rows
    csat_rows = []
    if ticket_ids:
        csat_rows = (
            await session.execute(
                select(CustomerFeedback).where(
                    CustomerFeedback.organization_id == organization_id,
                    CustomerFeedback.ticket_id.in_(ticket_ids),
                )
            )
        ).scalars().all()
    avg_csat = round(sum(c.rating for c in csat_rows) / len(csat_rows), 2) if csat_rows else 0.0

    # AI predictions & suggestions
    predictions = []
    suggestions = []
    if ticket_ids:
        predictions = (
            await session.execute(
                select(AIPrediction).where(
                    AIPrediction.organization_id == organization_id,
                    AIPrediction.ticket_id.in_(ticket_ids),
                )
            )
        ).scalars().all()
        suggestions = (
            await session.execute(
                select(AIResponseSuggestion).where(
                    AIResponseSuggestion.organization_id == organization_id,
                    AIResponseSuggestion.ticket_id.in_(ticket_ids),
                )
            )
        ).scalars().all()

    reviewed_suggestions = [s for s in suggestions if s.status in {"accepted", "edited_accepted", "rejected"}]
    accepted_suggestions = [s for s in reviewed_suggestions if s.status in {"accepted", "edited_accepted"}]
    ai_acceptance_rate = (
        round((len(accepted_suggestions) / len(reviewed_suggestions)) * 100.0, 2)
        if reviewed_suggestions
        else 0.0
    )

    # Category & Sentiment distributions
    categories_map = {
        c.id: c.name
        for c in (
            await session.execute(select(Category).where(Category.organization_id == organization_id))
        ).scalars().all()
    }
    latest_pred_by_ticket: dict[UUID, AIPrediction] = {}
    for p in predictions:
        existing = latest_pred_by_ticket.get(p.ticket_id)
        if existing is None or p.created_at > existing.created_at:
            latest_pred_by_ticket[p.ticket_id] = p

    cat_counter: Counter[str] = Counter()
    sentiment_counter: Counter[str] = Counter()
    daily_counter: dict[str, dict[str, int]] = defaultdict(lambda: {"created": 0, "resolved": 0})

    for t in tickets:
        pred = latest_pred_by_ticket.get(t.id)
        cat_name = categories_map.get(t.category_id) if t.category_id else (pred.predicted_category if pred else "Uncategorized")
        cat_counter[cat_name] += 1
        if pred:
            sentiment_counter[pred.sentiment] += 1
        day_key = t.created_at.strftime("%Y-%m-%d")
        daily_counter[day_key]["created"] += 1
        if t.resolved_at:
            daily_counter[t.resolved_at.strftime("%Y-%m-%d")]["resolved"] += 1

    # Agent workload & performance
    members = (
        await session.execute(
            select(OrganizationMember, User)
            .join(User, OrganizationMember.user_id == User.id)
            .where(OrganizationMember.organization_id == organization_id)
        )
    ).all()
    member_names = {m.id: u.full_name for m, u in members}

    agent_stats: dict[UUID, dict[str, Any]] = {}
    for m, u in members:
        agent_stats[m.id] = {
            "member_id": str(m.id),
            "agent_name": u.full_name,
            "team_name": m.team_name or "General",
            "assigned_total": 0,
            "open_count": 0,
            "resolved_count": 0,
            "avg_resolution_minutes": 0.0,
            "_res_samples": [],
        }

    for t in tickets:
        if t.assigned_agent_id and t.assigned_agent_id in agent_stats:
            row = agent_stats[t.assigned_agent_id]
            row["assigned_total"] += 1
            if t.status in {"resolved", "closed"}:
                row["resolved_count"] += 1
                created = _as_utc(t.created_at)
                resolved = _as_utc(t.resolved_at)
                if created and resolved and resolved >= created:
                    row["_res_samples"].append((resolved - created).total_seconds() / 60.0)
            else:
                row["open_count"] += 1

    agent_performance = []
    for row in agent_stats.values():
        samples = row.pop("_res_samples")
        row["avg_resolution_minutes"] = round(sum(samples) / len(samples), 2) if samples else 0.0
        if row["assigned_total"] > 0 or len(agent_performance) < 10:
            agent_performance.append(row)

    return {
        "kpis": {
            "total_tickets": total_tickets,
            "open_tickets": open_tickets,
            "resolved_tickets": resolved_tickets,
            "avg_first_response_minutes": avg_frt,
            "avg_resolution_minutes": avg_res,
            "sla_compliance_pct": sla_compliance,
            "csat_score": avg_csat,
            "csat_responses": len(csat_rows),
            "ai_automation_rate_pct": ai_acceptance_rate,
            "escalation_rate_pct": escalation_rate,
            "reopened_ticket_pct": reopened_pct,
        },
        "category_distribution": [{"name": k, "value": v} for k, v in cat_counter.most_common()],
        "sentiment_distribution": [{"name": k, "value": v} for k, v in sentiment_counter.most_common()],
        "daily_volume": [
            {"date": day, **vals} for day, vals in sorted(daily_counter.items())
        ],
        "agent_workload": agent_performance,
    }


async def export_tickets_csv(session: AsyncSession, organization_id: UUID) -> str:
    """Export organization tickets to CSV from actual database records."""
    tickets = (
        await session.execute(
            select(Ticket)
            .where(Ticket.organization_id == organization_id, Ticket.deleted_at.is_(None))
            .order_by(Ticket.created_at.desc())
        )
    ).scalars().all()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "ticket_number",
        "subject",
        "status",
        "priority",
        "source",
        "is_escalated",
        "sla_breached",
        "reopened_count",
        "created_at",
        "first_responded_at",
        "resolved_at",
    ])
    for t in tickets:
        writer.writerow([
            t.ticket_number,
            t.subject,
            t.status,
            t.priority,
            t.source,
            t.is_escalated,
            t.sla_breached,
            t.reopened_count,
            t.created_at.isoformat() if t.created_at else "",
            t.first_responded_at.isoformat() if t.first_responded_at else "",
            t.resolved_at.isoformat() if t.resolved_at else "",
        ])
    return buf.getvalue()
