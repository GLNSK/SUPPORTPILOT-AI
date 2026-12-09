"""Pydantic schemas for tickets, messages, SLA policies, categories, and customer feedback."""

from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.auth import ORMModel


class CategoryCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    description: Optional[str] = Field(default=None, max_length=255)
    parent_id: Optional[UUID] = None


class CategoryOut(ORMModel):
    id: UUID
    name: str
    description: Optional[str]
    parent_id: Optional[UUID]
    is_active: bool


class SLAPolicyUpsert(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    priority: str = Field(pattern=r"^(low|medium|high|critical)$")
    first_response_minutes: int = Field(ge=1, le=10080)
    resolution_minutes: int = Field(ge=5, le=43200)
    is_active: bool = True


class SLAPolicyOut(ORMModel):
    id: UUID
    name: str
    priority: str
    first_response_minutes: int
    resolution_minutes: int
    is_active: bool


class TicketCreateRequest(BaseModel):
    subject: str = Field(min_length=3, max_length=255)
    description: str = Field(min_length=5, max_length=10000)
    priority: str = Field(default="medium", pattern=r"^(low|medium|high|critical)$")
    category_id: Optional[UUID] = None
    source: str = Field(default="portal", pattern=r"^(portal|email|api|whatsapp)$")
    customer_email: Optional[str] = None
    customer_name: Optional[str] = None
    tags: list[str] = []


class TicketUpdateRequest(BaseModel):
    status: Optional[str] = Field(default=None, pattern=r"^(open|in_progress|pending|resolved|closed)$")
    priority: Optional[str] = Field(default=None, pattern=r"^(low|medium|high|critical)$")
    category_id: Optional[UUID] = None


class TicketAssignRequest(BaseModel):
    assigned_to_member_id: Optional[UUID] = None
    reason: Optional[str] = Field(default=None, max_length=255)


class TicketMessageCreateRequest(BaseModel):
    body: str = Field(min_length=1, max_length=10000)
    is_internal_note: bool = False
    ai_suggestion_id: Optional[UUID] = None


class TicketFeedbackCreateRequest(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: Optional[str] = Field(default=None, max_length=2000)


class TicketMessageOut(ORMModel):
    id: UUID
    sender_type: str
    sender_user_id: Optional[UUID]
    body: str
    is_internal_note: bool
    ai_suggestion_id: Optional[UUID]
    created_at: datetime


class TicketAttachmentOut(ORMModel):
    id: UUID
    original_filename: str
    mime_type: str
    size_bytes: int
    created_at: datetime


class TicketOut(ORMModel):
    id: UUID
    organization_id: UUID
    ticket_number: str
    customer_id: UUID
    category_id: Optional[UUID]
    assigned_agent_id: Optional[UUID]
    subject: str
    description: str
    status: str
    priority: str
    source: str
    first_response_due_at: Optional[datetime]
    resolution_due_at: Optional[datetime]
    first_responded_at: Optional[datetime]
    resolved_at: Optional[datetime]
    closed_at: Optional[datetime]
    reopened_count: int
    is_escalated: bool
    sla_breached: bool
    created_at: datetime
    updated_at: datetime


class TicketDetailOut(TicketOut):
    customer_name: str
    customer_email: str
    assigned_agent_name: Optional[str] = None
    category_name: Optional[str] = None
    tags: list[str] = []
    messages: list[TicketMessageOut] = []
    attachments: list[TicketAttachmentOut] = []
    feedback_rating: Optional[int] = None
    feedback_comment: Optional[str] = None
