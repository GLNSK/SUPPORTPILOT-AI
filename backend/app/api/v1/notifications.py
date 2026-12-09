"""In-app notifications endpoints."""

from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import AuthContext, get_auth_context
from app.core.database import get_db
from app.core.exceptions import AppException
from app.models import Notification

router = APIRouter(prefix="/notifications", tags=["Notifications"])


@router.get("")
async def list_notifications(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> dict:
    stmt = select(Notification).where(Notification.recipient_user_id == ctx.user.id)
    if ctx.organization_id:
        stmt = stmt.where(Notification.organization_id == ctx.organization_id)
    rows = (await db.execute(stmt.order_by(Notification.created_at.desc()).limit(50))).scalars().all()
    unread = sum(1 for r in rows if not r.is_read)
    return {
        "unread_count": unread,
        "items": [
            {
                "id": str(n.id),
                "ticket_id": str(n.ticket_id) if n.ticket_id else None,
                "type": n.type,
                "title": n.title,
                "message": n.message,
                "is_read": n.is_read,
                "created_at": n.created_at.isoformat(),
            }
            for n in rows
        ],
    }


@router.patch("/{notification_id}/read")
async def mark_notification_read(
    notification_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> dict:
    notif = (
        await db.execute(
            select(Notification).where(
                Notification.id == notification_id,
                Notification.recipient_user_id == ctx.user.id,
            )
        )
    ).scalar_one_or_none()
    if notif is None:
        raise AppException(status.HTTP_404_NOT_FOUND, "NOTIFICATION_NOT_FOUND", "Notification not found")
    notif.is_read = True
    notif.read_at = datetime.now(timezone.utc)
    await db.commit()
    return {"id": str(notif.id), "is_read": True}
