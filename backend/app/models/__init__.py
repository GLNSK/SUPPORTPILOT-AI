"""ORM models export registry."""

from app.models.ai import AIPrediction, AIResponseSuggestion
from app.models.automation import AutomationExecution, AutomationRule, Notification
from app.models.base import Base
from app.models.billing import (
    AuditLog,
    Integration,
    Payment,
    Subscription,
    SubscriptionPlan,
    UsageRecord,
)
from app.models.knowledge import DocumentChunk, KnowledgeArticle, KnowledgeDocument
from app.models.tenant import (
    Customer,
    Organization,
    OrganizationMember,
    Permission,
    Role,
    RolePermission,
    User,
)
from app.models.ticket import (
    Category,
    CustomerFeedback,
    SLAPolicy,
    Tag,
    Ticket,
    TicketAssignment,
    TicketAttachment,
    TicketMessage,
    TicketTag,
)

__all__ = [
    "Base",
    "Organization",
    "User",
    "Role",
    "Permission",
    "RolePermission",
    "OrganizationMember",
    "Customer",
    "Category",
    "SLAPolicy",
    "Ticket",
    "TicketMessage",
    "TicketAttachment",
    "TicketAssignment",
    "Tag",
    "TicketTag",
    "CustomerFeedback",
    "KnowledgeArticle",
    "KnowledgeDocument",
    "DocumentChunk",
    "AIPrediction",
    "AIResponseSuggestion",
    "AutomationRule",
    "AutomationExecution",
    "Notification",
    "SubscriptionPlan",
    "Subscription",
    "UsageRecord",
    "Payment",
    "Integration",
    "AuditLog",
]
