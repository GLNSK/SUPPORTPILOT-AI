"""Authentication, onboarding, customer portal signup, and token lifecycle endpoints."""

from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import APIRouter, Cookie, Depends, Request, Response, status
import jwt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import AuthContext, get_auth_context
from app.core.config import get_settings
from app.core.database import get_db
from app.core.exceptions import AppException
from app.core.permissions import ROLE_PERMISSIONS, RoleName
from app.core.rate_limit import rate_limit_dependency
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.models import (
    AuditLog,
    Category,
    Customer,
    Organization,
    OrganizationMember,
    Role,
    Subscription,
    SubscriptionPlan,
    User,
)
from app.schemas.auth import (
    AuthSessionResponse,
    LoginRequest,
    OrganizationSummary,
    RegisterCustomerPortalRequest,
    RegisterOrgRequest,
    UserSummary,
)
from app.services.seed import ensure_system_seed
from app.services.sla import ensure_default_sla_policies

router = APIRouter(prefix="/auth", tags=["Authentication"])

DEFAULT_CATEGORIES = [
    ("Billing & Refunds", "Refund requests, invoices, and billing adjustments"),
    ("Payments", "Card failures, UPI, and checkout issues"),
    ("Authentication", "Sign-in, SSO, MFA, and password resets"),
    ("Account Management", "Account recovery and workspace settings"),
    ("Technical Support", "Bugs, API errors, and performance incidents"),
    ("Product Inquiry", "Feature questions and plan comparisons"),
    ("Shipping & Delivery", "Order tracking and delivery issues"),
    ("General", "General customer questions"),
]


def _set_refresh_cookie(response: Response, token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        key="refresh_token",
        value=token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        max_age=settings.refresh_token_expire_days * 86400,
        path="/api/v1/auth",
    )


@router.post(
    "/register",
    response_model=AuthSessionResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit_dependency("auth_register", 15, 60))],
)
async def register_organization(
    payload: RegisterOrgRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> AuthSessionResponse:
    """Onboard a new organization with its Owner account, Free subscription, default SLAs & categories."""
    await ensure_system_seed(db)

    existing_user = (await db.execute(select(User).where(User.email == payload.email.lower()))).scalar_one_or_none()
    if existing_user:
        raise AppException(status.HTTP_409_CONFLICT, "EMAIL_EXISTS", "An account with this email already exists")

    existing_org = (
        await db.execute(select(Organization).where(Organization.slug == payload.organization_slug.lower()))
    ).scalar_one_or_none()
    if existing_org:
        raise AppException(status.HTTP_409_CONFLICT, "ORG_SLUG_EXISTS", "Organization slug is already taken")

    org = Organization(
        name=payload.organization_name.strip(),
        slug=payload.organization_slug.lower(),
        status="active",
        settings_json={
            "ai_tone": "professional, empathetic, and concise",
            "ai_confidence_threshold": 0.70,
            "brand_accent": "#7C3AED",
        },
    )
    db.add(org)
    await db.flush()

    user = User(
        email=payload.email.lower(),
        password_hash=hash_password(payload.password),
        full_name=payload.full_name.strip(),
        is_platform_admin=False,
        is_active=True,
        last_login_at=datetime.now(timezone.utc),
    )
    db.add(user)
    await db.flush()

    owner_role = (await db.execute(select(Role).where(Role.name == RoleName.ORG_OWNER.value))).scalar_one()
    db.add(
        OrganizationMember(
            organization_id=org.id,
            user_id=user.id,
            role_id=owner_role.id,
            team_name="Leadership",
            status="active",
        )
    )

    free_plan = (await db.execute(select(SubscriptionPlan).where(SubscriptionPlan.code == "free"))).scalar_one()
    now = datetime.now(timezone.utc)
    db.add(
        Subscription(
            organization_id=org.id,
            plan_id=free_plan.id,
            status="active",
            billing_cycle="monthly",
            provider="razorpay",
            current_period_start=now,
            current_period_end=now + timedelta(days=30),
        )
    )

    for cat_name, cat_desc in DEFAULT_CATEGORIES:
        db.add(Category(organization_id=org.id, name=cat_name, description=cat_desc))

    await ensure_default_sla_policies(db, org.id)
    db.add(
        AuditLog(
            organization_id=org.id,
            actor_user_id=user.id,
            action="organization.onboarded",
            resource_type="organization",
            resource_id=str(org.id),
            ip_address=request.client.host if request.client else None,
        )
    )
    await db.commit()

    claims = {"org_id": str(org.id), "role": RoleName.ORG_OWNER.value}
    access_token = create_access_token(str(user.id), extra_claims=claims)
    refresh_token = create_refresh_token(str(user.id), extra_claims=claims)
    _set_refresh_cookie(response, refresh_token)

    return AuthSessionResponse(
        access_token=access_token,
        user=UserSummary.model_validate(user),
        organization=OrganizationSummary.model_validate(org),
        role=RoleName.ORG_OWNER.value,
        permissions=sorted(ROLE_PERMISSIONS[RoleName.ORG_OWNER.value]),
    )


@router.post(
    "/portal/register",
    response_model=AuthSessionResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit_dependency("auth_portal_register", 20, 60))],
)
async def register_customer_portal(
    payload: RegisterCustomerPortalRequest,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> AuthSessionResponse:
    """Register a customer account scoped to an organization's support portal."""
    await ensure_system_seed(db)

    org = (
        await db.execute(
            select(Organization).where(
                Organization.slug == payload.organization_slug.lower(),
                Organization.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if org is None or org.status == "suspended":
        raise AppException(status.HTTP_404_NOT_FOUND, "ORG_NOT_FOUND", "Organization portal not found")

    email_lower = payload.email.lower()
    user = (await db.execute(select(User).where(User.email == email_lower))).scalar_one_or_none()
    if user is not None:
        raise AppException(status.HTTP_409_CONFLICT, "EMAIL_EXISTS", "An account with this email already exists")

    user = User(
        email=email_lower,
        password_hash=hash_password(payload.password),
        full_name=payload.full_name.strip(),
        is_platform_admin=False,
        is_active=True,
        last_login_at=datetime.now(timezone.utc),
    )
    db.add(user)
    await db.flush()

    existing_customer = (
        await db.execute(
            select(Customer).where(Customer.organization_id == org.id, Customer.email == email_lower)
        )
    ).scalar_one_or_none()
    if existing_customer:
        existing_customer.user_id = user.id
        existing_customer.full_name = payload.full_name.strip()
    else:
        db.add(
            Customer(
                organization_id=org.id,
                user_id=user.id,
                email=email_lower,
                full_name=payload.full_name.strip(),
            )
        )

    await db.commit()

    claims = {"org_id": str(org.id), "role": RoleName.CUSTOMER.value}
    access_token = create_access_token(str(user.id), extra_claims=claims)
    refresh_token = create_refresh_token(str(user.id), extra_claims=claims)
    _set_refresh_cookie(response, refresh_token)

    return AuthSessionResponse(
        access_token=access_token,
        user=UserSummary.model_validate(user),
        organization=OrganizationSummary.model_validate(org),
        role=RoleName.CUSTOMER.value,
        permissions=sorted(ROLE_PERMISSIONS[RoleName.CUSTOMER.value]),
    )


@router.post(
    "/login",
    response_model=AuthSessionResponse,
    dependencies=[Depends(rate_limit_dependency("auth_login", 20, 60))],
)
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> AuthSessionResponse:
    """Authenticate user and issue tenant-scoped JWT access and refresh tokens."""
    user = (await db.execute(select(User).where(User.email == payload.email.lower()))).scalar_one_or_none()
    if user is None or not verify_password(payload.password, user.password_hash):
        raise AppException(status.HTTP_401_UNAUTHORIZED, "INVALID_CREDENTIALS", "Invalid email or password")
    if not user.is_active:
        raise AppException(status.HTTP_403_FORBIDDEN, "USER_DISABLED", "This user account has been disabled")

    user.last_login_at = datetime.now(timezone.utc)

    if user.is_platform_admin and not payload.organization_slug:
        db.add(
            AuditLog(
                actor_user_id=user.id,
                action="super_admin.login",
                resource_type="user",
                resource_id=str(user.id),
                ip_address=request.client.host if request.client else None,
            )
        )
        await db.commit()
        claims = {"role": RoleName.SUPER_ADMIN.value}
        access_token = create_access_token(str(user.id), extra_claims=claims)
        refresh_token = create_refresh_token(str(user.id), extra_claims=claims)
        _set_refresh_cookie(response, refresh_token)
        return AuthSessionResponse(
            access_token=access_token,
            user=UserSummary.model_validate(user),
            organization=None,
            role=RoleName.SUPER_ADMIN.value,
            permissions=sorted(ROLE_PERMISSIONS[RoleName.SUPER_ADMIN.value]),
        )

    # Resolve team membership first, or customer portal profile
    member_query = (
        select(OrganizationMember, Organization, Role)
        .join(Organization, OrganizationMember.organization_id == Organization.id)
        .join(Role, OrganizationMember.role_id == Role.id)
        .where(
            OrganizationMember.user_id == user.id,
            OrganizationMember.status == "active",
            Organization.deleted_at.is_(None),
        )
    )
    if payload.organization_slug:
        member_query = member_query.where(Organization.slug == payload.organization_slug.lower())

    member_row = (await db.execute(member_query)).first()
    if member_row:
        _, org, role_obj = member_row
        if org.status == "suspended":
            raise AppException(status.HTTP_403_FORBIDDEN, "ORG_SUSPENDED", "Organization account is suspended")
        role_name = role_obj.name
    else:
        cust_query = (
            select(Customer, Organization)
            .join(Organization, Customer.organization_id == Organization.id)
            .where(Customer.user_id == user.id, Organization.deleted_at.is_(None))
        )
        if payload.organization_slug:
            cust_query = cust_query.where(Organization.slug == payload.organization_slug.lower())
        cust_row = (await db.execute(cust_query)).first()
        if not cust_row:
            raise AppException(status.HTTP_403_FORBIDDEN, "NO_ORG_ACCESS", "No active workspace or portal membership found")
        _, org = cust_row
        role_name = RoleName.CUSTOMER.value

    db.add(
        AuditLog(
            organization_id=org.id,
            actor_user_id=user.id,
            action="user.login",
            resource_type="user",
            resource_id=str(user.id),
            ip_address=request.client.host if request.client else None,
        )
    )
    await db.commit()

    claims = {"org_id": str(org.id), "role": role_name}
    access_token = create_access_token(str(user.id), extra_claims=claims)
    refresh_token = create_refresh_token(str(user.id), extra_claims=claims)
    _set_refresh_cookie(response, refresh_token)

    return AuthSessionResponse(
        access_token=access_token,
        user=UserSummary.model_validate(user),
        organization=OrganizationSummary.model_validate(org),
        role=role_name,
        permissions=sorted(ROLE_PERMISSIONS.get(role_name, set())),
    )


@router.post("/refresh", response_model=AuthSessionResponse)
async def refresh_session(
    response: Response,
    refresh_token: str | None = Cookie(default=None),
    db: AsyncSession = Depends(get_db),
) -> AuthSessionResponse:
    """Rotate refresh cookie and issue a fresh short-lived access token."""
    if not refresh_token:
        raise AppException(status.HTTP_401_UNAUTHORIZED, "NO_REFRESH_TOKEN", "Refresh token cookie missing")

    try:
        payload = decode_token(refresh_token)
    except jwt.PyJWTError as exc:
        raise AppException(status.HTTP_401_UNAUTHORIZED, "INVALID_REFRESH_TOKEN", "Invalid or expired refresh token") from exc

    if payload.get("type") != "refresh":
        raise AppException(status.HTTP_401_UNAUTHORIZED, "INVALID_TOKEN_TYPE", "Invalid refresh token")

    user_id = UUID(payload["sub"])
    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if user is None or not user.is_active:
        raise AppException(status.HTTP_401_UNAUTHORIZED, "USER_INACTIVE", "User inactive")

    role_name = payload.get("role", RoleName.SUPPORT_AGENT.value)
    org_id = payload.get("org_id")
    org = None
    claims = {"role": role_name}
    if org_id:
        org = (await db.execute(select(Organization).where(Organization.id == UUID(org_id)))).scalar_one_or_none()
        claims["org_id"] = org_id

    new_access = create_access_token(str(user.id), extra_claims=claims)
    new_refresh = create_refresh_token(str(user.id), family_id=payload.get("fam"), extra_claims=claims)
    _set_refresh_cookie(response, new_refresh)

    return AuthSessionResponse(
        access_token=new_access,
        user=UserSummary.model_validate(user),
        organization=OrganizationSummary.model_validate(org) if org else None,
        role=role_name,
        permissions=sorted(ROLE_PERMISSIONS.get(role_name, set())),
    )


@router.post("/logout")
async def logout(response: Response) -> dict:
    response.delete_cookie("refresh_token", path="/api/v1/auth")
    return {"status": "logged_out"}


@router.get("/me", response_model=AuthSessionResponse)
async def get_me(ctx: AuthContext = Depends(get_auth_context)) -> AuthSessionResponse:
    return AuthSessionResponse(
        access_token="",
        user=UserSummary.model_validate(ctx.user),
        organization=OrganizationSummary.model_validate(ctx.organization) if ctx.organization else None,
        role=ctx.role,
        permissions=sorted(ctx.permissions),
    )
