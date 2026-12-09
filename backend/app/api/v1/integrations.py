"""Integrations configuration (SMTP, Webhook, Public API Key) & public inbound ticket API."""

import json
import secrets
from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, Header, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import AuthContext, require_roles
from app.core.database import get_db
from app.core.exceptions import AppException
from app.core.permissions import RoleName
from app.core.security import decrypt_secret, encrypt_secret
from app.models import Customer, Integration, Organization, Ticket, TicketMessage
from app.schemas.domain import IntegrationUpsertRequest
from app.schemas.ticket import TicketCreateRequest
from app.services.ai_engine import run_ticket_ai_pipeline
from app.services.billing import check_entitlement, record_ai_usage, record_ticket_usage
from app.services.sla import resolve_sla_deadlines

router = APIRouter(prefix="/integrations", tags=["Integrations"])

STANDARD_INTEGRATION_TYPES = [
    ("email_smtp", "SMTP Email Delivery"),
    ("email_imap", "Inbound Email-to-Ticket (IMAP)"),
    ("webhook_outbound", "Outbound Event Webhooks"),
    ("whatsapp_business", "WhatsApp Business Cloud API"),
    ("public_api_key", "Public Support REST API Key"),
]


@router.get("")
async def list_integrations(
    ctx: AuthContext = Depends(require_roles(RoleName.ORG_OWNER.value, RoleName.SUPPORT_MANAGER.value)),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    rows = (
        await db.execute(select(Integration).where(Integration.organization_id == ctx.organization_id))
    ).scalars().all()
    by_type = {r.type: r for r in rows}

    output = []
    for int_type, default_name in STANDARD_INTEGRATION_TYPES:
        rec = by_type.get(int_type)
        if rec:
            output.append(
                {
                    "id": str(rec.id),
                    "type": rec.type,
                    "name": rec.name,
                    "status": rec.status,
                    "last_verified_at": rec.last_verified_at.isoformat() if rec.last_verified_at else None,
                    "last_error": rec.last_error,
                    "configured": rec.status == "active",
                }
            )
        else:
            output.append(
                {
                    "id": None,
                    "type": int_type,
                    "name": default_name,
                    "status": "not_configured",
                    "last_verified_at": None,
                    "last_error": None,
                    "configured": False,
                }
            )
    return output


@router.post("")
async def upsert_integration(
    payload: IntegrationUpsertRequest,
    ctx: AuthContext = Depends(require_roles(RoleName.ORG_OWNER.value)),
    db: AsyncSession = Depends(get_db),
) -> dict:
    existing = (
        await db.execute(
            select(Integration).where(
                Integration.organization_id == ctx.organization_id,
                Integration.type == payload.type,
            )
        )
    ).scalar_one_or_none()

    config_data = dict(payload.config)
    generated_api_key = None
    if payload.type == "public_api_key" and not config_data.get("api_key"):
        generated_api_key = f"sp_live_{secrets.token_hex(20)}"
        config_data["api_key"] = generated_api_key

    encrypted = encrypt_secret(json.dumps(config_data))
    new_status = "active" if (payload.is_active and config_data) else "not_configured"

    if existing:
        existing.name = payload.name.strip()
        existing.encrypted_config = encrypted
        existing.status = new_status
        existing.last_verified_at = datetime.now(timezone.utc) if new_status == "active" else None
        existing.last_error = None
        rec = existing
    else:
        rec = Integration(
            organization_id=ctx.organization_id,
            type=payload.type,
            name=payload.name.strip(),
            status=new_status,
            encrypted_config=encrypted,
            last_verified_at=datetime.now(timezone.utc) if new_status == "active" else None,
        )
        db.add(rec)

    await db.commit()
    await db.refresh(rec)
    return {
        "id": str(rec.id),
        "type": rec.type,
        "name": rec.name,
        "status": rec.status,
        "generated_api_key": generated_api_key,
    }


@router.post("/inbound/ticket", status_code=status.HTTP_201_CREATED)
async def create_inbound_api_ticket(
    payload: TicketCreateRequest,
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Create a ticket from external systems authenticated via organization Public API Key."""
    if not x_api_key:
        raise AppException(status.HTTP_401_UNAUTHORIZED, "API_KEY_REQUIRED", "Missing X-API-Key header")

    integrations = (
        await db.execute(
            select(Integration).where(
                Integration.type == "public_api_key",
                Integration.status == "active",
            )
        )
    ).scalars().all()

    matched_org_id: UUID | None = None
    for integ in integrations:
        if not integ.encrypted_config:
            continue
        cfg = json.loads(decrypt_secret(integ.encrypted_config))
        if cfg.get("api_key") == x_api_key:
            matched_org_id = integ.organization_id
            break

    if matched_org_id is None:
        raise AppException(status.HTTP_401_UNAUTHORIZED, "INVALID_API_KEY", "Invalid or inactive API key")

    await check_entitlement(db, matched_org_id, "ticket")
    org = (await db.execute(select(Organization).where(Organization.id == matched_org_id))).scalar_one()

    email = (payload.customer_email or "api-customer@external.local").lower()
    cust = (
        await db.execute(
            select(Customer).where(Customer.organization_id == org.id, Customer.email == email)
        )
    ).scalar_one_or_none()
    if cust is None:
        cust = Customer(
            organization_id=org.id,
            email=email,
            full_name=(payload.customer_name or "API Customer").strip(),
        )
        db.add(cust)
        await db.flush()

    count = (
        await db.execute(select(func.count(Ticket.id)).where(Ticket.organization_id == org.id))
    ).scalar_one()
    ticket_number = f"SP-{1001 + int(count or 0)}"
    policy_id, frt_due, res_due = await resolve_sla_deadlines(db, org.id, payload.priority)

    ticket = Ticket(
        organization_id=org.id,
        ticket_number=ticket_number,
        customer_id=cust.id,
        sla_policy_id=policy_id,
        subject=payload.subject.strip(),
        description=payload.description.strip(),
        status="open",
        priority=payload.priority,
        source="api",
        first_response_due_at=frt_due,
        resolution_due_at=res_due,
    )
    db.add(ticket)
    await db.flush()
    db.add(
        TicketMessage(
            organization_id=org.id,
            ticket_id=ticket.id,
            sender_type="customer",
            body=payload.description.strip(),
            is_internal_note=False,
        )
    )
    await record_ticket_usage(db, org.id)
    prediction, _ = await run_ticket_ai_pipeline(db, ticket, org)
    await record_ai_usage(db, org.id, prediction.token_usage)
    await db.commit()
    return {"id": str(ticket.id), "ticket_number": ticket.ticket_number, "status": ticket.status}
