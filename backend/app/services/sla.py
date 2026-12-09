"""SLA deadline calculation and breach detection helpers."""

from datetime import datetime, timedelta, timezone
from typing import Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import SLAPolicy, Ticket

DEFAULT_SLA_MINUTES = {
    "low": (480, 2880),       # 8h FRT, 48h resolution
    "medium": (240, 1440),    # 4h FRT, 24h resolution
    "high": (60, 480),        # 1h FRT, 8h resolution
    "critical": (15, 120),    # 15m FRT, 2h resolution
}


async def ensure_default_sla_policies(session: AsyncSession, organization_id: UUID) -> None:
    """Create default SLA policies for a newly onboarded organization."""
    existing = (
        await session.execute(
            select(SLAPolicy).where(SLAPolicy.organization_id == organization_id)
        )
    ).scalars().all()
    if existing:
        return
    for priority, (frt, res) in DEFAULT_SLA_MINUTES.items():
        session.add(
            SLAPolicy(
                organization_id=organization_id,
                name=f"Default {priority.title()} SLA",
                priority=priority,
                first_response_minutes=frt,
                resolution_minutes=res,
                is_active=True,
            )
        )
    await session.flush()


async def resolve_sla_deadlines(
    session: AsyncSession,
    organization_id: UUID,
    priority: str,
    created_at: Optional[datetime] = None,
) -> tuple[Optional[UUID], datetime, datetime]:
    """Compute first_response_due_at and resolution_due_at from org SLA policy or defaults."""
    now = created_at or datetime.now(timezone.utc)
    policy = (
        await session.execute(
            select(SLAPolicy).where(
                SLAPolicy.organization_id == organization_id,
                SLAPolicy.priority == priority,
                SLAPolicy.is_active.is_(True),
            )
        )
    ).scalar_one_or_none()

    if policy:
        frt_mins = policy.first_response_minutes
        res_mins = policy.resolution_minutes
        policy_id = policy.id
    else:
        frt_mins, res_mins = DEFAULT_SLA_MINUTES.get(priority, DEFAULT_SLA_MINUTES["medium"])
        policy_id = None

    return policy_id, now + timedelta(minutes=frt_mins), now + timedelta(minutes=res_mins)


def check_ticket_sla_breach(ticket: Ticket, now: Optional[datetime] = None) -> bool:
    """Determine if an active ticket has breached its SLA deadlines."""
    current = now or datetime.now(timezone.utc)
    if ticket.status in {"resolved", "closed"}:
        return ticket.sla_breached

    if ticket.first_responded_at is None and ticket.first_response_due_at is not None:
        due = ticket.first_response_due_at
        if due.tzinfo is None:
            due = due.replace(tzinfo=timezone.utc)
        if current > due:
            return True

    if ticket.resolution_due_at is not None:
        res_due = ticket.resolution_due_at
        if res_due.tzinfo is None:
            res_due = res_due.replace(tzinfo=timezone.utc)
        if current > res_due:
            return True

    return False
