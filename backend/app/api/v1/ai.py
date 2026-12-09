"""AI Intelligence insights, re-analysis, Agent Copilot workspace actions, and human approval gate."""

from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import AuthContext, require_roles
from app.core.database import get_db
from app.core.exceptions import AppException
from app.core.permissions import RoleName
from app.core.rate_limit import rate_limit_dependency
from app.models import AIPrediction, AIResponseSuggestion, AuditLog, Ticket, TicketMessage
from app.schemas.domain import CopilotRequest, SuggestionDecisionRequest
from app.services.ai_engine import run_copilot_action, run_ticket_ai_pipeline
from app.services.billing import record_ai_usage

router = APIRouter(prefix="/ai", tags=["AI Intelligence & Copilot"])


@router.get("/tickets/{ticket_id}/insights")
async def get_ticket_ai_insights(
    ticket_id: UUID,
    ctx: AuthContext = Depends(
        require_roles(RoleName.ORG_OWNER.value, RoleName.SUPPORT_MANAGER.value, RoleName.SUPPORT_AGENT.value)
    ),
    db: AsyncSession = Depends(get_db),
) -> dict:
    ticket = (
        await db.execute(
            select(Ticket).where(
                Ticket.id == ticket_id,
                Ticket.organization_id == ctx.organization_id,
                Ticket.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if ticket is None:
        raise AppException(status.HTTP_404_NOT_FOUND, "TICKET_NOT_FOUND", "Ticket not found")

    predictions = (
        await db.execute(
            select(AIPrediction)
            .where(AIPrediction.ticket_id == ticket.id, AIPrediction.organization_id == ctx.organization_id)
            .order_by(AIPrediction.created_at.desc())
        )
    ).scalars().all()

    suggestions = (
        await db.execute(
            select(AIResponseSuggestion)
            .where(
                AIResponseSuggestion.ticket_id == ticket.id,
                AIResponseSuggestion.organization_id == ctx.organization_id,
            )
            .order_by(AIResponseSuggestion.created_at.desc())
        )
    ).scalars().all()

    latest = predictions[0] if predictions else None
    return {
        "ticket_id": str(ticket.id),
        "latest_prediction": (
            {
                "id": str(latest.id),
                "model_provider": latest.model_provider,
                "model_name": latest.model_name,
                "predicted_intent": latest.predicted_intent,
                "predicted_category": latest.predicted_category,
                "sentiment": latest.sentiment,
                "urgency_score": latest.urgency_score,
                "recommended_priority": latest.recommended_priority,
                "confidence_score": latest.confidence_score,
                "requires_human_review": latest.requires_human_review,
                "explanation": latest.explanation,
                "signals": latest.signals_json,
                "created_at": latest.created_at.isoformat(),
            }
            if latest
            else None
        ),
        "suggestions": [
            {
                "id": str(s.id),
                "action_type": s.action_type,
                "suggested_text": s.suggested_text,
                "final_text": s.final_text,
                "citations": s.citations_json,
                "confidence_score": s.confidence_score,
                "status": s.status,
                "model_name": s.model_name,
                "created_at": s.created_at.isoformat(),
            }
            for s in suggestions
        ],
    }


@router.get("/pending-reviews")
async def list_pending_ai_reviews(
    ctx: AuthContext = Depends(
        require_roles(RoleName.ORG_OWNER.value, RoleName.SUPPORT_MANAGER.value, RoleName.SUPPORT_AGENT.value)
    ),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    """List pending AI draft suggestions across the organization for Copilot Queue review."""
    rows = (
        await db.execute(
            select(AIResponseSuggestion, Ticket)
            .join(Ticket, AIResponseSuggestion.ticket_id == Ticket.id)
            .where(
                AIResponseSuggestion.organization_id == ctx.organization_id,
                AIResponseSuggestion.status == "pending_review",
                Ticket.deleted_at.is_(None),
            )
            .order_by(AIResponseSuggestion.created_at.desc())
            .limit(50)
        )
    ).all()
    return [
        {
            "suggestion_id": str(s.id),
            "ticket_id": str(t.id),
            "ticket_number": t.ticket_number,
            "ticket_subject": t.subject,
            "ticket_priority": t.priority,
            "action_type": s.action_type,
            "suggested_text": s.suggested_text,
            "confidence_score": s.confidence_score,
            "citations": s.citations_json,
            "created_at": s.created_at.isoformat(),
        }
        for s, t in rows
    ]


@router.post("/tickets/{ticket_id}/reanalyze")
async def reanalyze_ticket(
    ticket_id: UUID,
    ctx: AuthContext = Depends(
        require_roles(RoleName.ORG_OWNER.value, RoleName.SUPPORT_MANAGER.value, RoleName.SUPPORT_AGENT.value)
    ),
    db: AsyncSession = Depends(get_db),
) -> dict:
    assert ctx.organization is not None
    ticket = (
        await db.execute(
            select(Ticket).where(
                Ticket.id == ticket_id,
                Ticket.organization_id == ctx.organization_id,
                Ticket.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if ticket is None:
        raise AppException(status.HTTP_404_NOT_FOUND, "TICKET_NOT_FOUND", "Ticket not found")

    prediction, suggestion = await run_ticket_ai_pipeline(db, ticket, ctx.organization)
    await record_ai_usage(db, ctx.organization.id, prediction.token_usage)
    await db.commit()
    return {
        "prediction_id": str(prediction.id),
        "suggestion_id": str(suggestion.id),
        "predicted_intent": prediction.predicted_intent,
        "confidence_score": prediction.confidence_score,
    }


@router.post(
    "/copilot/suggest",
    dependencies=[Depends(rate_limit_dependency("ai_copilot", 30, 60))],
)
async def copilot_suggest(
    payload: CopilotRequest,
    ctx: AuthContext = Depends(
        require_roles(RoleName.ORG_OWNER.value, RoleName.SUPPORT_MANAGER.value, RoleName.SUPPORT_AGENT.value)
    ),
    db: AsyncSession = Depends(get_db),
) -> dict:
    assert ctx.organization is not None
    ticket = (
        await db.execute(
            select(Ticket).where(
                Ticket.id == payload.ticket_id,
                Ticket.organization_id == ctx.organization_id,
                Ticket.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if ticket is None:
        raise AppException(status.HTTP_404_NOT_FOUND, "TICKET_NOT_FOUND", "Ticket not found")

    res = await run_copilot_action(
        session=db,
        ticket=ticket,
        organization=ctx.organization,
        action=payload.action,
        draft_text=payload.draft_text,
        target_language=payload.target_language,
    )
    await record_ai_usage(db, ctx.organization.id, res["tokens_used"])
    await db.commit()
    return res


@router.post("/suggestions/{suggestion_id}/decision")
async def decide_suggestion(
    suggestion_id: UUID,
    payload: SuggestionDecisionRequest,
    ctx: AuthContext = Depends(
        require_roles(RoleName.ORG_OWNER.value, RoleName.SUPPORT_MANAGER.value, RoleName.SUPPORT_AGENT.value)
    ),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Record explicit human decision on an AI draft; optionally post approved reply to ticket."""
    suggestion = (
        await db.execute(
            select(AIResponseSuggestion).where(
                AIResponseSuggestion.id == suggestion_id,
                AIResponseSuggestion.organization_id == ctx.organization_id,
            )
        )
    ).scalar_one_or_none()
    if suggestion is None:
        raise AppException(status.HTTP_404_NOT_FOUND, "SUGGESTION_NOT_FOUND", "AI suggestion not found")

    suggestion.status = payload.decision
    suggestion.reviewed_by_user_id = ctx.user.id
    suggestion.reviewed_at = datetime.now(timezone.utc)
    if payload.final_text is not None:
        suggestion.final_text = payload.final_text

    posted_message_id = None
    if payload.send_as_reply and payload.decision in {"accepted", "edited_accepted"}:
        reply_body = (payload.final_text or suggestion.suggested_text).strip()
        ticket = (await db.execute(select(Ticket).where(Ticket.id == suggestion.ticket_id))).scalar_one()
        msg = TicketMessage(
            organization_id=ctx.organization_id,
            ticket_id=ticket.id,
            sender_type="ai_approved",
            sender_user_id=ctx.user.id,
            body=reply_body,
            is_internal_note=False,
            ai_suggestion_id=suggestion.id,
        )
        db.add(msg)
        if ticket.first_responded_at is None:
            ticket.first_responded_at = datetime.now(timezone.utc)
        if ticket.status == "open":
            ticket.status = "in_progress"
        await db.flush()
        posted_message_id = str(msg.id)

    db.add(
        AuditLog(
            organization_id=ctx.organization_id,
            actor_user_id=ctx.user.id,
            action=f"ai.suggestion_{payload.decision}",
            resource_type="ai_response_suggestion",
            resource_id=str(suggestion.id),
        )
    )
    await db.commit()
    return {
        "id": str(suggestion.id),
        "status": suggestion.status,
        "posted_message_id": posted_message_id,
    }
