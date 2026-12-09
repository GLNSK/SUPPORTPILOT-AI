"""Pydantic schemas for auth, organizations, users, and common pagination."""

from datetime import datetime
from typing import Any, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class RegisterOrgRequest(BaseModel):
    organization_name: str = Field(min_length=2, max_length=160)
    organization_slug: str = Field(min_length=2, max_length=100, pattern=r"^[a-z0-9-]+$")
    full_name: str = Field(min_length=2, max_length=160)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class RegisterCustomerPortalRequest(BaseModel):
    organization_slug: str = Field(min_length=2, max_length=100)
    full_name: str = Field(min_length=2, max_length=160)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)
    organization_slug: Optional[str] = None


class UserSummary(ORMModel):
    id: UUID
    email: EmailStr
    full_name: str
    is_platform_admin: bool
    is_active: bool


class OrganizationSummary(ORMModel):
    id: UUID
    name: str
    slug: str
    domain: Optional[str] = None
    status: str
    settings_json: dict[str, Any] = {}


class AuthSessionResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserSummary
    organization: Optional[OrganizationSummary] = None
    role: str
    permissions: list[str]


class OrganizationUpdateRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=160)
    domain: Optional[str] = Field(default=None, max_length=255)
    settings_json: Optional[dict[str, Any]] = None


class InviteMemberRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=160)
    role_name: str = Field(pattern=r"^(org_owner|support_manager|support_agent)$")
    team_name: Optional[str] = Field(default=None, max_length=80)
    temporary_password: str = Field(default="SupportPilot@123", min_length=8, max_length=128)


class UpdateMemberRequest(BaseModel):
    role_name: Optional[str] = Field(default=None, pattern=r"^(org_owner|support_manager|support_agent)$")
    team_name: Optional[str] = Field(default=None, max_length=80)
    status: Optional[str] = Field(default=None, pattern=r"^(active|disabled)$")


class MemberOut(BaseModel):
    id: UUID
    user_id: UUID
    email: str
    full_name: str
    role: str
    team_name: Optional[str]
    status: str
    joined_at: Optional[datetime]
