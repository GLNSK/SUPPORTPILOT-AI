"""FastAPI dependencies for authentication, RBAC permissions, and strict multi-tenant isolation."""

from dataclasses import dataclass
from typing import Optional
from uuid import UUID

from fastapi import Depends, Header, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import apply_tenant_rls_context, get_db
from app.core.exceptions import AppException
from app.core.permissions import ROLE_PERMISSIONS, RoleName, has_permission
from app.core.security import decode_token
from app.models import Customer, Organization, OrganizationMember, Role, User

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass
class AuthContext:
    user: User
    role: str
    permissions: set[str]
    organization: Optional[Organization] = None
    organization_id: Optional[UUID] = None
    member: Optional[OrganizationMember] = None
    customer: Optional[Customer] = None


async def get_auth_context(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    x_organization_id: Optional[str] = Header(default=None, alias="X-Organization-ID"),
    db: AsyncSession = Depends(get_db),
) -> AuthContext:
    """Resolve authenticated user, verified role, and strict tenant context from JWT."""
    if credentials is None or not credentials.credentials:
        raise AppException(status.HTTP_401_UNAUTHORIZED, "UNAUTHORIZED", "Authentication credentials required")

    try:
        payload = decode_token(credentials.credentials)
    except jwt.ExpiredSignatureError as exc:
        raise AppException(status.HTTP_401_UNAUTHORIZED, "TOKEN_EXPIRED", "Access token has expired") from exc
    except jwt.PyJWTError as exc:
        raise AppException(status.HTTP_401_UNAUTHORIZED, "INVALID_TOKEN", "Invalid authentication token") from exc

    if payload.get("type") != "access":
        raise AppException(status.HTTP_401_UNAUTHORIZED, "INVALID_TOKEN_TYPE", "Invalid token type")

    user_id = UUID(payload["sub"])
    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if user is None or not user.is_active:
        raise AppException(status.HTTP_401_UNAUTHORIZED, "USER_INACTIVE", "User account is inactive or missing")

    token_org_id = payload.get("org_id")
    token_role = payload.get("role")

    # Prevent cross-tenant header spoofing: non-platform-admins cannot switch org via header outside their JWT org
    if x_organization_id and not user.is_platform_admin:
        if str(token_org_id) != x_organization_id:
            raise AppException(
                status.HTTP_403_FORBIDDEN,
                "TENANT_FORBIDDEN",
                "Cross-organization access denied",
            )

    if user.is_platform_admin and token_role == RoleName.SUPER_ADMIN.value:
        return AuthContext(
            user=user,
            role=RoleName.SUPER_ADMIN.value,
            permissions=ROLE_PERMISSIONS[RoleName.SUPER_ADMIN.value],
        )

    if not token_org_id:
        raise AppException(status.HTTP_403_FORBIDDEN, "NO_TENANT_CONTEXT", "No organization context in session")

    org_uuid = UUID(token_org_id)
    org = (
        await db.execute(
            select(Organization).where(Organization.id == org_uuid, Organization.deleted_at.is_(None))
        )
    ).scalar_one_or_none()
    if org is None or org.status == "suspended":
        raise AppException(status.HTTP_403_FORBIDDEN, "ORG_UNAVAILABLE", "Organization is suspended or unavailable")

    await apply_tenant_rls_context(db, org.id)

    if token_role == RoleName.CUSTOMER.value:
        customer = (
            await db.execute(
                select(Customer).where(
                    Customer.organization_id == org.id,
                    Customer.user_id == user.id,
                )
            )
        ).scalar_one_or_none()
        if customer is None:
            raise AppException(status.HTTP_403_FORBIDDEN, "CUSTOMER_NOT_IN_ORG", "Customer profile not found in organization")
        return AuthContext(
            user=user,
            role=RoleName.CUSTOMER.value,
            permissions=ROLE_PERMISSIONS[RoleName.CUSTOMER.value],
            organization=org,
            organization_id=org.id,
            customer=customer,
        )

    member_row = (
        await db.execute(
            select(OrganizationMember, Role)
            .join(Role, OrganizationMember.role_id == Role.id)
            .where(
                OrganizationMember.organization_id == org.id,
                OrganizationMember.user_id == user.id,
                OrganizationMember.status == "active",
            )
        )
    ).first()
    if member_row is None:
        raise AppException(status.HTTP_403_FORBIDDEN, "MEMBERSHIP_INACTIVE", "Active organization membership required")

    member, role_obj = member_row
    return AuthContext(
        user=user,
        role=role_obj.name,
        permissions=ROLE_PERMISSIONS.get(role_obj.name, set()),
        organization=org,
        organization_id=org.id,
        member=member,
    )


def require_roles(*allowed_roles: str):
    """Dependency requiring the authenticated user to hold one of the specified roles."""

    async def _guard(ctx: AuthContext = Depends(get_auth_context)) -> AuthContext:
        if ctx.role not in allowed_roles:
            raise AppException(
                status.HTTP_403_FORBIDDEN,
                "ROLE_FORBIDDEN",
                f"Role '{ctx.role}' is not permitted to perform this action",
            )
        return ctx

    return _guard


def require_permission(permission: str):
    """Dependency requiring a specific granular RBAC permission."""

    async def _guard(ctx: AuthContext = Depends(get_auth_context)) -> AuthContext:
        if not has_permission(ctx.role, permission):
            raise AppException(
                status.HTTP_403_FORBIDDEN,
                "PERMISSION_FORBIDDEN",
                f"Missing required permission '{permission}'",
            )
        return ctx

    return _guard
