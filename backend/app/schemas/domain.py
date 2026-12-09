"""Pydantic schemas for Knowledge Base, AI Copilot, Automation, and Billing."""

from datetime import datetime
from typing import Any, Optional
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.auth import ORMModel


class KnowledgeArticleCreate(BaseModel):
    title: str = Field(min_length=3, max_length=255)
    content_markdown: str = Field(min_length=10)
    category_id: Optional[UUID] = None
    status: str = Field(default="published", pattern=r"^(draft|published|archived)$")
    is_public: bool = True
    is_ai_approved: bool = True


class KnowledgeArticleUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=3, max_length=255)
    content_markdown: Optional[str] = Field(default=None, min_length=10)
    status: Optional[str] = Field(default=None, pattern=r"^(draft|published|archived)$")
    is_public: Optional[bool] = None
    is_ai_approved: Optional[bool] = None


class KnowledgeArticleOut(ORMModel):
    id: UUID
    title: str
    slug: str
    content_markdown: str
    status: str
    is_public: bool
    is_ai_approved: bool
    version: int
    published_at: Optional[datetime]
    created_at: datetime
    updated_at: datetime


class KnowledgeDocumentOut(ORMModel):
    id: UUID
    title: str
    original_filename: str
    file_type: str
    size_bytes: int
    is_ai_approved: bool
    indexing_status: str
    error_message: Optional[str]
    chunk_count: int
    created_at: datetime


class KnowledgeSearchRequest(BaseModel):
    query: str = Field(min_length=2, max_length=1000)
    top_k: int = Field(default=5, ge=1, le=20)


class CopilotRequest(BaseModel):
    ticket_id: UUID
    action: str = Field(
        pattern=r"^(copilot_reply|rewrite|simplify|summarize|translate|detect_missing_info|troubleshooting_steps|find_duplicates|follow_up)$"
    )
    draft_text: Optional[str] = None
    target_language: str = "Spanish"


class SuggestionDecisionRequest(BaseModel):
    decision: str = Field(pattern=r"^(accepted|edited_accepted|rejected)$")
    final_text: Optional[str] = None
    send_as_reply: bool = False


class AutomationRuleCreate(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    description: Optional[str] = Field(default=None, max_length=500)
    trigger_event: str = Field(pattern=r"^(ticket_created|customer_replied|ai_predicted|sla_warning|sla_breached)$")
    conditions_json: dict[str, Any] = Field(default_factory=lambda: {"logic": "AND", "rules": []})
    actions_json: list[dict[str, Any]] = Field(default_factory=list)
    priority_order: int = 100
    is_active: bool = True


class AutomationRuleUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    conditions_json: Optional[dict[str, Any]] = None
    actions_json: Optional[list[dict[str, Any]]] = None
    priority_order: Optional[int] = None
    is_active: Optional[bool] = None


class CheckoutRequest(BaseModel):
    plan_code: str = Field(pattern=r"^(free|starter|pro|business)$")
    billing_cycle: str = Field(default="monthly", pattern=r"^(monthly|yearly)$")


class VerifyPaymentRequest(BaseModel):
    order_id: str
    payment_id: str
    signature: str = "sandbox_sig"


class IntegrationUpsertRequest(BaseModel):
    type: str = Field(pattern=r"^(email_smtp|email_imap|webhook_outbound|whatsapp_business|public_api_key)$")
    name: str = Field(min_length=2, max_length=120)
    config: dict[str, Any] = Field(default_factory=dict)
    is_active: bool = True
