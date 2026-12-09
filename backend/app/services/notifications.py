"""In-app and SMTP email notification dispatcher."""

import logging
import smtplib
from datetime import datetime, timezone
from email.message import EmailMessage
from typing import Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models import Notification, OrganizationMember, Role, User

logger = logging.getLogger(__name__)


async def create_notification(
    session: AsyncSession,
    organization_id: UUID,
    recipient_user_id: UUID,
    notif_type: str,
    title: str,
    message: str,
    ticket_id: Optional[UUID] = None,
    send_email: bool = False,
) -> Notification:
    """Persist an in-app notification and optionally dispatch email via SMTP if configured."""
    notif = Notification(
        organization_id=organization_id,
        recipient_user_id=recipient_user_id,
        ticket_id=ticket_id,
        type=notif_type,
        channel="in_app",
        title=title,
        message=message,
        is_read=False,
        sent_at=datetime.now(timezone.utc),
    )
    session.add(notif)
    await session.flush()

    if send_email:
        user = (await session.execute(select(User).where(User.id == recipient_user_id))).scalar_one_or_none()
        if user and user.email:
            dispatch_smtp_email_if_configured(user.email, title, message)
    return notif


async def notify_org_managers(
    session: AsyncSession,
    organization_id: UUID,
    notif_type: str,
    title: str,
    message: str,
    ticket_id: Optional[UUID] = None,
) -> list[Notification]:
    members = (
        await session.execute(
            select(OrganizationMember)
            .join(Role, OrganizationMember.role_id == Role.id)
            .where(
                OrganizationMember.organization_id == organization_id,
                OrganizationMember.status == "active",
                Role.name.in_(["org_owner", "support_manager"]),
            )
        )
    ).scalars().all()

    created: list[Notification] = []
    for m in members:
        n = await create_notification(
            session=session,
            organization_id=organization_id,
            recipient_user_id=m.user_id,
            notif_type=notif_type,
            title=title,
            message=message,
            ticket_id=ticket_id,
        )
        created.append(n)
    return created


def dispatch_smtp_email_if_configured(to_email: str, subject: str, body: str) -> bool:
    """Send email only when SMTP is genuinely configured; never pretend delivery."""
    settings = get_settings()
    if not settings.smtp_host or not settings.smtp_user:
        logger.debug("SMTP not configured; skipping outbound email to %s", to_email)
        return False
    try:
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = settings.smtp_from_email
        msg["To"] = to_email
        msg.set_content(body)
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=5) as server:
            server.starttls()
            server.login(settings.smtp_user, settings.smtp_password)
            server.send_message(msg)
        return True
    except Exception as exc:
        logger.warning("SMTP dispatch failed for %s: %s", to_email, exc)
        return False
