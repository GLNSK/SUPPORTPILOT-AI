"""Organization profile, categories, and SLA policy management endpoints."""

from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import AuthContext, require_permission, require_roles
from app.core.database import get_db
from app.core.exceptions import AppException
from app.core.permissions import RoleName
from app.models import AuditLog, Category, SLAPolicy
from app.schemas.auth import OrganizationSummary, OrganizationUpdateRequest
from app.schemas.ticket import CategoryCreate, CategoryOut, SLAPolicyOut, SLAPolicyUpsert

router = APIRouter(prefix="/organizations", tags=["Organizations"])


@router.get("/current", response_model=OrganizationSummary)
async def get_current_organization(
    ctx: AuthContext = Depends(require_permission("org:read")),
) -> OrganizationSummary:
    return OrganizationSummary.model_validate(ctx.organization)


@router.patch("/current", response_model=OrganizationSummary)
async def update_current_organization(
    payload: OrganizationUpdateRequest,
    ctx: AuthContext = Depends(require_roles(RoleName.ORG_OWNER.value)),
    db: AsyncSession = Depends(get_db),
) -> OrganizationSummary:
    assert ctx.organization is not None
    if payload.name is not None:
        ctx.organization.name = payload.name.strip()
    if payload.domain is not None:
        ctx.organization.domain = payload.domain.strip()
    if payload.settings_json is not None:
        merged = dict(ctx.organization.settings_json or {})
        merged.update(payload.settings_json)
        ctx.organization.settings_json = merged

    db.add(
        AuditLog(
            organization_id=ctx.organization_id,
            actor_user_id=ctx.user.id,
            action="organization.updated",
            resource_type="organization",
            resource_id=str(ctx.organization_id),
        )
    )
    await db.commit()
    await db.refresh(ctx.organization)
    return OrganizationSummary.model_validate(ctx.organization)


@router.get("/categories", response_model=list[CategoryOut])
async def list_categories(
    ctx: AuthContext = Depends(require_roles(
        RoleName.ORG_OWNER.value,
        RoleName.SUPPORT_MANAGER.value,
        RoleName.SUPPORT_AGENT.value,
        RoleName.CUSTOMER.value,
    )),
    db: AsyncSession = Depends(get_db),
) -> list[CategoryOut]:
    rows = (
        await db.execute(
            select(Category)
            .where(Category.organization_id == ctx.organization_id, Category.is_active.is_(True))
            .order_by(Category.name)
        )
    ).scalars().all()
    return [CategoryOut.model_validate(c) for c in rows]


@router.post("/categories", response_model=CategoryOut, status_code=status.HTTP_201_CREATED)
async def create_category(
    payload: CategoryCreate,
    ctx: AuthContext = Depends(require_roles(RoleName.ORG_OWNER.value, RoleName.SUPPORT_MANAGER.value)),
    db: AsyncSession = Depends(get_db),
) -> CategoryOut:
    existing = (
        await db.execute(
            select(Category).where(
                Category.organization_id == ctx.organization_id,
                Category.name == payload.name.strip(),
                Category.parent_id == payload.parent_id,
            )
        )
    ).scalar_one_or_none()
    if existing:
        raise AppException(status.HTTP_409_CONFLICT, "CATEGORY_EXISTS", "Category already exists")
    cat = Category(
        organization_id=ctx.organization_id,
        parent_id=payload.parent_id,
        name=payload.name.strip(),
        description=payload.description,
    )
    db.add(cat)
    await db.commit()
    await db.refresh(cat)
    return CategoryOut.model_validate(cat)


@router.get("/sla-policies", response_model=list[SLAPolicyOut])
async def list_sla_policies(
    ctx: AuthContext = Depends(require_roles(
        RoleName.ORG_OWNER.value, RoleName.SUPPORT_MANAGER.value, RoleName.SUPPORT_AGENT.value
    )),
    db: AsyncSession = Depends(get_db),
) -> list[SLAPolicyOut]:
    rows = (
        await db.execute(
            select(SLAPolicy).where(SLAPolicy.organization_id == ctx.organization_id)
        )
    ).scalars().all()
    return [SLAPolicyOut.model_validate(r) for r in rows]


@router.post("/sla-policies", response_model=SLAPolicyOut)
async def upsert_sla_policy(
    payload: SLAPolicyUpsert,
    ctx: AuthContext = Depends(require_roles(RoleName.ORG_OWNER.value, RoleName.SUPPORT_MANAGER.value)),
    db: AsyncSession = Depends(get_db),
) -> SLAPolicyOut:
    existing = (
        await db.execute(
            select(SLAPolicy).where(
                SLAPolicy.organization_id == ctx.organization_id,
                SLAPolicy.priority == payload.priority,
            )
        )
    ).scalar_one_or_none()
    if existing:
        existing.name = payload.name
        existing.first_response_minutes = payload.first_response_minutes
        existing.resolution_minutes = payload.resolution_minutes
        existing.is_active = payload.is_active
        policy = existing
    else:
        policy = SLAPolicy(
            organization_id=ctx.organization_id,
            name=payload.name,
            priority=payload.priority,
            first_response_minutes=payload.first_response_minutes,
            resolution_minutes=payload.resolution_minutes,
            is_active=payload.is_active,
        )
        db.add(policy)
    await db.commit()
    await db.refresh(policy)
    return SLAPolicyOut.model_validate(policy)
