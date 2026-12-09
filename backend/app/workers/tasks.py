"""Celery background tasks for AI triage, document indexing, and SLA breach monitoring."""

import asyncio
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models import KnowledgeDocument, Organization, Ticket
from app.services.ai_engine import run_ticket_ai_pipeline
from app.services.automation import evaluate_automation_rules
from app.services.billing import record_ai_usage
from app.services.knowledge import index_knowledge_document
from app.services.notifications import notify_org_managers
from app.services.sla import check_ticket_sla_breach
from app.services.storage import read_stored_bytes
from app.workers.celery_app import celery_app


def _run_async(coro):
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    return loop.create_task(coro)


async def run_ai_triage_async(ticket_id: UUID) -> dict:
    async with AsyncSessionLocal() as session:
        ticket = (await session.execute(select(Ticket).where(Ticket.id == ticket_id))).scalar_one_or_none()
        if ticket is None:
            return {"status": "missing"}
        org = (
            await session.execute(select(Organization).where(Organization.id == ticket.organization_id))
        ).scalar_one()
        prediction, _ = await run_ticket_ai_pipeline(session, ticket, org)
        await record_ai_usage(session, org.id, prediction.token_usage)
        await evaluate_automation_rules(
            session=session,
            ticket=ticket,
            trigger_event="ai_predicted",
            prediction=prediction,
        )
        await session.commit()
        return {"status": "completed", "prediction_id": str(prediction.id)}


@celery_app.task(name="app.workers.tasks.process_ticket_ai_task")
def process_ticket_ai_task(ticket_id: str) -> dict:
    return asyncio.run(run_ai_triage_async(UUID(ticket_id)))


@celery_app.task(name="app.workers.tasks.index_knowledge_document_task")
def index_knowledge_document_task(document_id: str) -> dict:
    async def _run():
        async with AsyncSessionLocal() as session:
            doc = (
                await session.execute(select(KnowledgeDocument).where(KnowledgeDocument.id == UUID(document_id)))
            ).scalar_one_or_none()
            if doc is None:
                return {"status": "missing"}
            raw_bytes = read_stored_bytes(doc.storage_key)
            chunks = await index_knowledge_document(session, doc, raw_bytes)
            await session.commit()
            return {"status": "indexed", "chunks": chunks}

    return asyncio.run(_run())


@celery_app.task(name="app.workers.tasks.scan_sla_breaches_task")
def scan_sla_breaches_task() -> dict:
    async def _run():
        async with AsyncSessionLocal() as session:
            now = datetime.now(timezone.utc)
            active_tickets = (
                await session.execute(
                    select(Ticket).where(
                        Ticket.status.in_(["open", "in_progress", "pending"]),
                        Ticket.sla_breached.is_(False),
                        Ticket.deleted_at.is_(None),
                    )
                )
            ).scalars().all()
            breached_count = 0
            for ticket in active_tickets:
                if check_ticket_sla_breach(ticket, now=now):
                    ticket.sla_breached = True
                    breached_count += 1
                    await notify_org_managers(
                        session=session,
                        organization_id=ticket.organization_id,
                        notif_type="sla_breach",
                        title=f"SLA Breached: {ticket.ticket_number}",
                        message=f"Ticket '{ticket.subject}' has exceeded its SLA deadline.",
                        ticket_id=ticket.id,
                    )
                    await evaluate_automation_rules(
                        session=session,
                        ticket=ticket,
                        trigger_event="sla_breached",
                    )
            await session.commit()
            return {"scanned": len(active_tickets), "newly_breached": breached_count}

    return asyncio.run(_run())
