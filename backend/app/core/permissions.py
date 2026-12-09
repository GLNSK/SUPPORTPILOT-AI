"""Role-Based Access Control (RBAC) definitions and permission catalog."""

from enum import Enum
from typing import Dict, Set


class RoleName(str, Enum):
    SUPER_ADMIN = "super_admin"
    ORG_OWNER = "org_owner"
    SUPPORT_MANAGER = "support_manager"
    SUPPORT_AGENT = "support_agent"
    CUSTOMER = "customer"


ROLE_PERMISSIONS: Dict[str, Set[str]] = {
    RoleName.SUPER_ADMIN.value: {
        "platform:manage",
        "platform:health",
        "platform:ai_config",
        "org:read",
    },
    RoleName.ORG_OWNER.value: {
        "org:read",
        "org:update",
        "team:read",
        "team:manage",
        "billing:read",
        "billing:manage",
        "integrations:read",
        "integrations:manage",
        "ticket:read",
        "ticket:create",
        "ticket:reply",
        "ticket:internal_note",
        "ticket:assign",
        "ticket:escalate",
        "ticket:update",
        "kb:read",
        "kb:write",
        "kb:publish",
        "ai:use",
        "ai:approve",
        "automation:read",
        "automation:manage",
        "analytics:read",
        "customer:read",
        "customer:manage",
    },
    RoleName.SUPPORT_MANAGER.value: {
        "org:read",
        "team:read",
        "ticket:read",
        "ticket:create",
        "ticket:reply",
        "ticket:internal_note",
        "ticket:assign",
        "ticket:escalate",
        "ticket:update",
        "kb:read",
        "kb:write",
        "kb:publish",
        "ai:use",
        "ai:approve",
        "automation:read",
        "automation:manage",
        "analytics:read",
        "customer:read",
        "customer:manage",
    },
    RoleName.SUPPORT_AGENT.value: {
        "org:read",
        "team:read",
        "ticket:read",
        "ticket:create",
        "ticket:reply",
        "ticket:internal_note",
        "ticket:assign_self",
        "ticket:escalate",
        "ticket:update",
        "kb:read",
        "kb:write",
        "ai:use",
        "ai:approve",
        "customer:read",
    },
    RoleName.CUSTOMER.value: {
        "portal:ticket_create",
        "portal:ticket_read_own",
        "portal:ticket_reply_own",
        "portal:ticket_reopen_own",
        "portal:feedback",
        "portal:kb_read",
    },
}


def has_permission(role_name: str, permission: str) -> bool:
    return permission in ROLE_PERMISSIONS.get(role_name, set())
