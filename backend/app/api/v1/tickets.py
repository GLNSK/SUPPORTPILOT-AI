"""Intelligent ticket lifecycle endpoints, attachments, SLA deadlines, replies, escalation & CSAT."""

from datetime import datetime, timezone
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, File, Query, UploadFile, status
from fastapi.responses import Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import AuthContext, get_auth_context
from app.core.database import get_db
from app.core.exceptions import AppException
from app.core.permissions import RoleName
from app.models import (
    AuditLog,
    Category,
    Customer,
    CustomerFeedback,
    OrganizationMember,
    Tag,
    Ticket,
    TicketAssignment,
    TicketAttachment,
    TicketMessage,
    TicketTag,
    User,
)
from app.schemas.ticket import (
    TicketAssignRequest,
    TicketAttachmentOut,
    TicketCreateRequest,
    TicketDetailOut,
    TicketFeedbackCreateRequest,
    TicketMessageCreateRequest,
    TicketMessageOut,
    TicketOut,
    TicketUpdateRequest,
)
from app.services.ai_engine import run_ticket_ai_pipeline
from app.services.automation import evaluate_automation_rules
from app.services.billing import check_entitlement, record_ai_usage, record_ticket_usage
from app.services.notifications import create_notification, notify_org_managers
from app.services.sla import resolve_sla_deadlines
from app.services.storage import read_stored_bytes, save_upload

router = APIRouter(prefix="/tickets", tags=["Tickets"])


async def _get_scoped_ticket(db: AsyncSession, ctx: AuthContext, ticket_id: UUID) -> Ticket:
    stmt = select(Ticket).where(
        Ticket.id == ticket_id,
        Ticket.organization_id == ctx.organization_id,
        Ticket.deleted_at.is_(None),
    )
    if ctx.role == RoleName.CUSTOMER.value:
        assert ctx.customer is not None
        stmt = stmt.where(Ticket.customer_id == ctx.customer.id)

    ticket = (await db.execute(stmt)).scalar_one_or_none()
    if ticket is None:
        raise AppException(status.HTTP_404_NOT_FOUND, "TICKET_NOT_FOUND", "Ticket not found")
    return ticket


async def _build_ticket_detail(db: AsyncSession, ctx: AuthContext, ticket: Ticket) -> TicketDetailOut:
    cust = (await db.execute(select(Customer).where(Customer.id == ticket.customer_id))).scalar_one()
    cat_name = None
    if ticket.category_id:
        cat = (await db.execute(select(Category).where(Category.id == ticket.category_id))).scalar_one_or_none()
        cat_name = cat.name if cat else None

    agent_name = None
    if ticket.assigned_agent_id:
        row = (
            await db.execute(
                select(User.full_name)
                .join(OrganizationMember, OrganizationMember.user_id == User.id)
                .where(OrganizationMember.id == ticket.assigned_agent_id)
            )
        ).first()
        agent_name = row[0] if row else None

    msg_stmt = select(TicketMessage).where(TicketMessage.ticket_id == ticket.id)
    if ctx.role == RoleName.CUSTOMER.value:
        msg_stmt = msg_stmt.where(TicketMessage.is_internal_note.is_(False))
    messages = (await db.execute(msg_stmt.order_by(TicketMessage.created_at.asc()))).scalars().all()

    attachments = (
        await db.execute(
            select(TicketAttachment)
            .where(TicketAttachment.ticket_id == ticket.id)
            .order_by(TicketAttachment.created_at.asc())
        )
    ).scalars().all()

    tag_rows = (
        await db.execute(
            select(Tag.name)
            .join(TicketTag, TicketTag.tag_id == Tag.id)
            .where(TicketTag.ticket_id == ticket.id)
        )
    ).scalars().all()

    feedback = (
        await db.execute(select(CustomerFeedback).where(CustomerFeedback.ticket_id == ticket.id))
    ).scalar_one_or_none()

    base = TicketOut.model_validate(ticket)
    return TicketDetailOut(
        **base.model_dump(),
        customer_name=cust.full_name,
        customer_email=cust.email,
        assigned_agent_name=agent_name,
        category_name=cat_name,
        tags=list(tag_rows),
        messages=[TicketMessageOut.model_validate(m) for m in messages],
        attachments=[TicketAttachmentOut.model_validate(a) for a in attachments],
        feedback_rating=feedback.rating if feedback else None,
        feedback_comment=feedback.comment if feedback else None,
    )


@router.get("")
async def list_tickets(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    priority: Optional[str] = Query(default=None),
    assigned_to: Optional[str] = Query(default=None),
    q: Optional[str] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> dict:
    if ctx.role == RoleName.SUPER_ADMIN.value:
        raise AppException(status.HTTP_403_FORBIDDEN, "TENANT_CONTEXT_REQUIRED", "Super Admin cannot query tenant tickets directly")

    stmt = select(Ticket).where(
        Ticket.organization_id == ctx.organization_id,
        Ticket.deleted_at.is_(None),
    )
    if ctx.role == RoleName.CUSTOMER.value:
        assert ctx.customer is not None
        stmt = stmt.where(Ticket.customer_id == ctx.customer.id)

    if status_filter:
        stmt = stmt.where(Ticket.status == status_filter)
    if priority:
        stmt = stmt.where(Ticket.priority == priority)
    if assigned_to == "me" and ctx.member:
        stmt = stmt.where(Ticket.assigned_agent_id == ctx.member.id)
    elif assigned_to == "unassigned":
        stmt = stmt.where(Ticket.assigned_agent_id.is_(None))
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            (Ticket.subject.ilike(like))
            | (Ticket.description.ilike(like))
            | (Ticket.ticket_number.ilike(like))
        )

    total = (await db.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
    items = (
        await db.execute(
            stmt.order_by(Ticket.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).scalars().all()

    return {
        "items": [TicketOut.model_validate(t).model_dump() for t in items],
        "total": int(total or 0),
        "page": page,
        "page_size": page_size,
    }


@router.post("", response_model=TicketDetailOut, status_code=status.HTTP_201_CREATED)
async def create_ticket(
    payload: TicketCreateRequest,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> TicketDetailOut:
    assert ctx.organization_id is not None and ctx.organization is not None
    await check_entitlement(db, ctx.organization_id, "ticket")

    if ctx.role == RoleName.CUSTOMER.value:
        assert ctx.customer is not None
        customer = ctx.customer
    else:
        email = (payload.customer_email or ctx.user.email).lower()
        customer = (
            await db.execute(
                select(Customer).where(
                    Customer.organization_id == ctx.organization_id,
                    Customer.email == email,
                )
            )
        ).scalar_one_or_none()
        if customer is None:
            customer = Customer(
                organization_id=ctx.organization_id,
                email=email,
                full_name=(payload.customer_name or email.split("@")[0]).strip(),
            )
            db.add(customer)
            await db.flush()

    count = (
        await db.execute(select(func.count(Ticket.id)).where(Ticket.organization_id == ctx.organization_id))
    ).scalar_one()
    ticket_number = f"SP-{1001 + int(count or 0)}"
    policy_id, frt_due, res_due = await resolve_sla_deadlines(db, ctx.organization_id, payload.priority)

    ticket = Ticket(
        organization_id=ctx.organization_id,
        ticket_number=ticket_number,
        customer_id=customer.id,
        category_id=payload.category_id,
        sla_policy_id=policy_id,
        subject=payload.subject.strip(),
        description=payload.description.strip(),
        status="open",
        priority=payload.priority,
        source=payload.source,
        first_response_due_at=frt_due,
        resolution_due_at=res_due,
    )
    db.add(ticket)
    await db.flush()

    db.add(
        TicketMessage(
            organization_id=ctx.organization_id,
            ticket_id=ticket.id,
            sender_type="customer",
            sender_user_id=ctx.user.id,
            body=payload.description.strip(),
            is_internal_note=False,
        )
    )

    for tag_name in payload.tags:
        clean_tag = tag_name.strip().lower()[:64]
        if not clean_tag:
            continue
        tag = (
            await db.execute(
                select(Tag).where(Tag.organization_id == ctx.organization_id, Tag.name == clean_tag)
            )
        ).scalar_one_or_none()
        if tag is None:
            tag = Tag(organization_id=ctx.organization_id, name=clean_tag)
            db.add(tag)
            await db.flush()
        db.add(TicketTag(ticket_id=ticket.id, tag_id=tag.id, organization_id=ctx.organization_id))

    await record_ticket_usage(db, ctx.organization_id)

    # Run AI triage & automation pipeline
    prediction, _ = await run_ticket_ai_pipeline(db, ticket, ctx.organization)
    await record_ai_usage(db, ctx.organization_id, prediction.token_usage)
    await evaluate_automation_rules(db, ticket, "ticket_created", prediction=prediction)
    await evaluate_automation_rules(db, ticket, "ai_predicted", prediction=prediction)

    if ticket.priority == "critical" or prediction.recommended_priority == "critical":
        await notify_org_managers(
            db,
            ctx.organization_id,
            "escalation",
            f"High-Urgency Ticket: {ticket.ticket_number}",
            f"Ticket '{ticket.subject}' was flagged with urgency score {prediction.urgency_score:.2f}.",
            ticket_id=ticket.id,
        )

    db.add(
        AuditLog(
            organization_id=ctx.organization_id,
            actor_user_id=ctx.user.id,
            action="ticket.created",
            resource_type="ticket",
            resource_id=str(ticket.id),
        )
    )
    await db.commit()
    await db.refresh(ticket)
    return await _build_ticket_detail(db, ctx, ticket)


@router.get("/{ticket_id}", response_model=TicketDetailOut)
async def get_ticket(
    ticket_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> TicketDetailOut:
    ticket = await _get_scoped_ticket(db, ctx, ticket_id)
    return await _build_ticket_detail(db, ctx, ticket)


@router.patch("/{ticket_id}", response_model=TicketDetailOut)
async def update_ticket(
    ticket_id: UUID,
    payload: TicketUpdateRequest,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> TicketDetailOut:
    if ctx.role == RoleName.CUSTOMER.value:
        raise AppException(status.HTTP_403_FORBIDDEN, "ROLE_FORBIDDEN", "Customers cannot modify ticket properties directly")
    ticket = await _get_scoped_ticket(db, ctx, ticket_id)
    now = datetime.now(timezone.utc)

    if payload.status is not None:
        ticket.status = payload.status
        if payload.status == "resolved":
            ticket.resolved_at = now
        elif payload.status == "closed":
            ticket.closed_at = now
    if payload.priority is not None and payload.priority != ticket.priority:
        ticket.priority = payload.priority
        policy_id, frt_due, res_due = await resolve_sla_deadlines(db, ctx.organization_id, payload.priority, ticket.created_at)
        ticket.sla_policy_id = policy_id
        ticket.first_response_due_at = frt_due
        ticket.resolution_due_at = res_due
    if payload.category_id is not None:
        ticket.category_id = payload.category_id

    await db.commit()
    await db.refresh(ticket)
    return await _build_ticket_detail(db, ctx, ticket)


@router.post("/{ticket_id}/messages", response_model=TicketMessageOut, status_code=status.HTTP_201_CREATED)
async def add_ticket_message(
    ticket_id: UUID,
    payload: TicketMessageCreateRequest,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> TicketMessageOut:
    ticket = await _get_scoped_ticket(db, ctx, ticket_id)
    is_customer = ctx.role == RoleName.CUSTOMER.value
    if is_customer and payload.is_internal_note:
        raise AppException(status.HTTP_403_FORBIDDEN, "FORBIDDEN", "Customers cannot create internal notes")

    sender_type = "customer" if is_customer else ("ai_approved" if payload.ai_suggestion_id else "agent")
    msg = TicketMessage(
        organization_id=ctx.organization_id,
        ticket_id=ticket.id,
        sender_type=sender_type,
        sender_user_id=ctx.user.id,
        body=payload.body.strip(),
        is_internal_note=payload.is_internal_note,
        ai_suggestion_id=payload.ai_suggestion_id,
    )
    db.add(msg)

    now = datetime.now(timezone.utc)
    if not is_customer and not payload.is_internal_note:
        if ticket.first_responded_at is None:
            ticket.first_responded_at = now
        if ticket.status == "open":
            ticket.status = "in_progress"
    elif is_customer:
        if ticket.status == "pending":
            ticket.status = "in_progress"
        await evaluate_automation_rules(db, ticket, "customer_replied")
        if ticket.assigned_agent_id:
            member = (
                await db.execute(select(OrganizationMember).where(OrganizationMember.id == ticket.assigned_agent_id))
            ).scalar_one_or_none()
            if member:
                await create_notification(
                    db,
                    ctx.organization_id,
                    member.user_id,
                    "new_reply",
                    f"New reply on {ticket.ticket_number}",
                    f"Customer replied on '{ticket.subject}'.",
                    ticket_id=ticket.id,
                )

    await db.commit()
    await db.refresh(msg)
    return TicketMessageOut.model_validate(msg)


@router.post("/{ticket_id}/assign", response_model=TicketDetailOut)
async def assign_ticket(
    ticket_id: UUID,
    payload: TicketAssignRequest,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> TicketDetailOut:
    if ctx.role == RoleName.CUSTOMER.value:
        raise AppException(status.HTTP_403_FORBIDDEN, "FORBIDDEN", "Customers cannot assign tickets")
    ticket = await _get_scoped_ticket(db, ctx, ticket_id)
    target_id = payload.assigned_to_member_id or (ctx.member.id if ctx.member else None)

    if ctx.role == RoleName.SUPPORT_AGENT.value and ctx.member and target_id != ctx.member.id:
        raise AppException(status.HTTP_403_FORBIDDEN, "FORBIDDEN", "Agents can only self-claim tickets")

    if target_id:
        member = (
            await db.execute(
                select(OrganizationMember).where(
                    OrganizationMember.id == target_id,
                    OrganizationMember.organization_id == ctx.organization_id,
                    OrganizationMember.status == "active",
                )
            )
        ).scalar_one_or_none()
        if member is None:
            raise AppException(status.HTTP_404_NOT_FOUND, "MEMBER_NOT_FOUND", "Assignee not found in organization")
        ticket.assigned_agent_id = member.id
        await create_notification(
            db,
            ctx.organization_id,
            member.user_id,
            "ticket_assigned",
            f"Assigned {ticket.ticket_number}",
            f"You were assigned to ticket '{ticket.subject}'.",
            ticket_id=ticket.id,
        )
    else:
        ticket.assigned_agent_id = None

    db.add(
        TicketAssignment(
            organization_id=ctx.organization_id,
            ticket_id=ticket.id,
            assigned_to_member_id=target_id,
            assigned_by_user_id=ctx.user.id,
            assignment_source="manual",
            reason=payload.reason,
        )
    )
    await db.commit()
    await db.refresh(ticket)
    return await _build_ticket_detail(db, ctx, ticket)


@router.post("/{ticket_id}/escalate", response_model=TicketDetailOut)
async def escalate_ticket(
    ticket_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> TicketDetailOut:
    if ctx.role == RoleName.CUSTOMER.value:
        raise AppException(status.HTTP_403_FORBIDDEN, "FORBIDDEN", "Customers cannot manually escalate")
    ticket = await _get_scoped_ticket(db, ctx, ticket_id)
    ticket.is_escalated = True
    if ticket.priority in {"low", "medium"}:
        ticket.priority = "high"

    await notify_org_managers(
        db,
        ctx.organization_id,
        "escalation",
        f"Ticket Escalated: {ticket.ticket_number}",
        f"{ctx.user.full_name} escalated '{ticket.subject}'.",
        ticket_id=ticket.id,
    )
    db.add(
        AuditLog(
            organization_id=ctx.organization_id,
            actor_user_id=ctx.user.id,
            action="ticket.escalated",
            resource_type="ticket",
            resource_id=str(ticket.id),
        )
    )
    await db.commit()
    await db.refresh(ticket)
    return await _build_ticket_detail(db, ctx, ticket)


@router.post("/{ticket_id}/reopen", response_model=TicketDetailOut)
async def reopen_ticket(
    ticket_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> TicketDetailOut:
    ticket = await _get_scoped_ticket(db, ctx, ticket_id)
    if ticket.status not in {"resolved", "closed"}:
        raise AppException(status.HTTP_400_BAD_REQUEST, "INVALID_TRANSITION", "Only resolved or closed tickets can be reopened")
    ticket.status = "open"
    ticket.reopened_count += 1
    ticket.resolved_at = None
    ticket.closed_at = None
    db.add(
        TicketMessage(
            organization_id=ctx.organization_id,
            ticket_id=ticket.id,
            sender_type="system",
            sender_user_id=ctx.user.id,
            body=f"Ticket reopened by {ctx.user.full_name}.",
            is_internal_note=False,
        )
    )
    await db.commit()
    await db.refresh(ticket)
    return await _build_ticket_detail(db, ctx, ticket)


@router.post("/{ticket_id}/attachments", response_model=TicketAttachmentOut, status_code=status.HTTP_201_CREATED)
async def upload_ticket_attachment(
    ticket_id: UUID,
    file: UploadFile = File(...),
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> TicketAttachmentOut:
    ticket = await _get_scoped_ticket(db, ctx, ticket_id)
    safe_name, storage_key, mime, size_bytes, checksum, _ = await save_upload(
        file,
        organization_id=ctx.organization_id,
        subfolder=f"tickets/{ticket.id}",
    )
    att = TicketAttachment(
        organization_id=ctx.organization_id,
        ticket_id=ticket.id,
        uploaded_by_user_id=ctx.user.id,
        original_filename=safe_name,
        storage_key=storage_key,
        mime_type=mime,
        size_bytes=size_bytes,
        sha256_checksum=checksum,
    )
    db.add(att)
    await db.commit()
    await db.refresh(att)
    return TicketAttachmentOut.model_validate(att)


@router.get("/{ticket_id}/attachments/{attachment_id}/download")
async def download_ticket_attachment(
    ticket_id: UUID,
    attachment_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> Response:
    await _get_scoped_ticket(db, ctx, ticket_id)
    att = (
        await db.execute(
            select(TicketAttachment).where(
                TicketAttachment.id == attachment_id,
                TicketAttachment.ticket_id == ticket_id,
                TicketAttachment.organization_id == ctx.organization_id,
            )
        )
    ).scalar_one_or_none()
    if att is None:
        raise AppException(status.HTTP_404_NOT_FOUND, "ATTACHMENT_NOT_FOUND", "Attachment not found")
    data = read_stored_bytes(att.storage_key)
    return Response(
        content=data,
        media_type=att.mime_type,
        headers={"Content-Disposition": f'attachment; filename="{att.original_filename}"'},
    )


@router.post("/{ticket_id}/feedback")
async def submit_ticket_feedback(
    ticket_id: UUID,
    payload: TicketFeedbackCreateRequest,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> dict:
    ticket = await _get_scoped_ticket(db, ctx, ticket_id)
    existing = (
        await db.execute(select(CustomerFeedback).where(CustomerFeedback.ticket_id == ticket.id))
    ).scalar_one_or_none()
    if existing:
        existing.rating = payload.rating
        existing.comment = payload.comment
    else:
        db.add(
            CustomerFeedback(
                organization_id=ctx.organization_id,
                ticket_id=ticket.id,
                customer_id=ticket.customer_id,
                rating=payload.rating,
                comment=payload.comment,
            )
        )
    await db.commit()
    return {"status": "feedback_recorded", "rating": payload.rating}
