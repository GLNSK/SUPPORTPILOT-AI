"""Organization-scoped customer management endpoints."""

from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import AuthContext, require_permission
from app.core.database import get_db
from app.core.exceptions import AppException
from app.models import Customer, Ticket

router = APIRouter(prefix="/customers", tags=["Customers"])


class CustomerCreateRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=160)
    phone: str | None = None
    company_name: str | None = None


@router.get("")
async def list_customers(
    q: str | None = Query(default=None),
    ctx: AuthContext = Depends(require_permission("customer:read")),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    stmt = select(Customer).where(Customer.organization_id == ctx.organization_id)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where((Customer.full_name.ilike(like)) | (Customer.email.ilike(like)))
    customers = (await db.execute(stmt.order_by(Customer.created_at.desc()))).scalars().all()

    results = []
    for c in customers:
        ticket_count = (
            await db.execute(
                select(func.count(Ticket.id)).where(
                    Ticket.organization_id == ctx.organization_id,
                    Ticket.customer_id == c.id,
                )
            )
        ).scalar_one()
        results.append(
            {
                "id": str(c.id),
                "email": c.email,
                "full_name": c.full_name,
                "phone": c.phone,
                "company_name": c.company_name,
                "ticket_count": int(ticket_count or 0),
                "created_at": c.created_at.isoformat(),
            }
        )
    return results


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_customer(
    payload: CustomerCreateRequest,
    ctx: AuthContext = Depends(require_permission("customer:manage")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    existing = (
        await db.execute(
            select(Customer).where(
                Customer.organization_id == ctx.organization_id,
                Customer.email == payload.email.lower(),
            )
        )
    ).scalar_one_or_none()
    if existing:
        raise AppException(status.HTTP_409_CONFLICT, "CUSTOMER_EXISTS", "Customer email already exists in this organization")

    cust = Customer(
        organization_id=ctx.organization_id,
        email=payload.email.lower(),
        full_name=payload.full_name.strip(),
        phone=payload.phone,
        company_name=payload.company_name,
    )
    db.add(cust)
    await db.commit()
    await db.refresh(cust)
    return {
        "id": str(cust.id),
        "email": cust.email,
        "full_name": cust.full_name,
        "phone": cust.phone,
        "company_name": cust.company_name,
        "created_at": cust.created_at.isoformat(),
    }


@router.get("/{customer_id}")
async def get_customer_detail(
    customer_id: UUID,
    ctx: AuthContext = Depends(require_permission("customer:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    cust = (
        await db.execute(
            select(Customer).where(
                Customer.id == customer_id,
                Customer.organization_id == ctx.organization_id,
            )
        )
    ).scalar_one_or_none()
    if cust is None:
        raise AppException(status.HTTP_404_NOT_FOUND, "CUSTOMER_NOT_FOUND", "Customer not found")

    tickets = (
        await db.execute(
            select(Ticket)
            .where(Ticket.organization_id == ctx.organization_id, Ticket.customer_id == cust.id)
            .order_by(Ticket.created_at.desc())
        )
    ).scalars().all()
    return {
        "id": str(cust.id),
        "email": cust.email,
        "full_name": cust.full_name,
        "phone": cust.phone,
        "company_name": cust.company_name,
        "tickets": [
            {
                "id": str(t.id),
                "ticket_number": t.ticket_number,
                "subject": t.subject,
                "status": t.status,
                "priority": t.priority,
                "created_at": t.created_at.isoformat(),
            }
            for t in tickets
        ],
    }
