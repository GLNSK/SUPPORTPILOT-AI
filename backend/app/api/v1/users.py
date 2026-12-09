"""Team management endpoints (listing, inviting, updating roles/status) with plan seat checks."""

from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import AuthContext, require_permission, require_roles
from app.core.database import get_db
from app.core.exceptions import AppException
from app.core.permissions import RoleName
from app.core.security import hash_password
from app.models import AuditLog, OrganizationMember, Role, User
from app.schemas.auth import InviteMemberRequest, MemberOut, UpdateMemberRequest
from app.services.billing import check_entitlement

router = APIRouter(prefix="/users", tags=["Team & Users"])


@router.get("/team", response_model=list[MemberOut])
async def list_team_members(
    ctx: AuthContext = Depends(require_permission("team:read")),
    db: AsyncSession = Depends(get_db),
) -> list[MemberOut]:
    rows = (
        await db.execute(
            select(OrganizationMember, User, Role)
            .join(User, OrganizationMember.user_id == User.id)
            .join(Role, OrganizationMember.role_id == Role.id)
            .where(OrganizationMember.organization_id == ctx.organization_id)
            .order_by(OrganizationMember.created_at.asc())
        )
    ).all()
    return [
        MemberOut(
            id=m.id,
            user_id=u.id,
            email=u.email,
            full_name=u.full_name,
            role=r.name,
            team_name=m.team_name,
            status=m.status,
            joined_at=m.joined_at,
        )
        for m, u, r in rows
    ]


@router.post("/team/invite", response_model=MemberOut, status_code=status.HTTP_201_CREATED)
async def invite_team_member(
    payload: InviteMemberRequest,
    ctx: AuthContext = Depends(require_roles(RoleName.ORG_OWNER.value)),
    db: AsyncSession = Depends(get_db),
) -> MemberOut:
    assert ctx.organization_id is not None
    await check_entitlement(db, ctx.organization_id, "agent")

    role_obj = (await db.execute(select(Role).where(Role.name == payload.role_name))).scalar_one()
    email_lower = payload.email.lower()
    user = (await db.execute(select(User).where(User.email == email_lower))).scalar_one_or_none()
    if user is None:
        user = User(
            email=email_lower,
            password_hash=hash_password(payload.temporary_password),
            full_name=payload.full_name.strip(),
            is_platform_admin=False,
            is_active=True,
        )
        db.add(user)
        await db.flush()

    existing_member = (
        await db.execute(
            select(OrganizationMember).where(
                OrganizationMember.organization_id == ctx.organization_id,
                OrganizationMember.user_id == user.id,
            )
        )
    ).scalar_one_or_none()
    if existing_member:
        raise AppException(status.HTTP_409_CONFLICT, "MEMBER_EXISTS", "User is already a member of this organization")

    member = OrganizationMember(
        organization_id=ctx.organization_id,
        user_id=user.id,
        role_id=role_obj.id,
        team_name=payload.team_name,
        status="active",
    )
    db.add(member)
    db.add(
        AuditLog(
            organization_id=ctx.organization_id,
            actor_user_id=ctx.user.id,
            action="team.member_invited",
            resource_type="organization_member",
            resource_id=str(user.id),
            changes_json={"role": payload.role_name, "team": payload.team_name},
        )
    )
    await db.commit()
    await db.refresh(member)

    return MemberOut(
        id=member.id,
        user_id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=role_obj.name,
        team_name=member.team_name,
        status=member.status,
        joined_at=member.joined_at,
    )


@router.patch("/team/{member_id}", response_model=MemberOut)
async def update_team_member(
    member_id: UUID,
    payload: UpdateMemberRequest,
    ctx: AuthContext = Depends(require_roles(RoleName.ORG_OWNER.value)),
    db: AsyncSession = Depends(get_db),
) -> MemberOut:
    row = (
        await db.execute(
            select(OrganizationMember, User, Role)
            .join(User, OrganizationMember.user_id == User.id)
            .join(Role, OrganizationMember.role_id == Role.id)
            .where(
                OrganizationMember.id == member_id,
                OrganizationMember.organization_id == ctx.organization_id,
            )
        )
    ).first()
    if row is None:
        raise AppException(status.HTTP_404_NOT_FOUND, "MEMBER_NOT_FOUND", "Team member not found")

    member, user, role_obj = row
    if payload.role_name is not None:
        role_obj = (await db.execute(select(Role).where(Role.name == payload.role_name))).scalar_one()
        member.role_id = role_obj.id
    if payload.team_name is not None:
        member.team_name = payload.team_name
    if payload.status is not None:
        if member.user_id == ctx.user.id and payload.status == "disabled":
            raise AppException(status.HTTP_400_BAD_REQUEST, "CANNOT_DISABLE_SELF", "Cannot disable your own owner seat")
        member.status = payload.status

    await db.commit()
    return MemberOut(
        id=member.id,
        user_id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=role_obj.name,
        team_name=member.team_name,
        status=member.status,
        joined_at=member.joined_at,
    )
