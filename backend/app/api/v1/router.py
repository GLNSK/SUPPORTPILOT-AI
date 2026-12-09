"""Versioned API v1 router registry."""

from fastapi import APIRouter

from app.api.v1 import (
    admin,
    ai,
    analytics,
    auth,
    automation,
    customers,
    integrations,
    knowledge,
    notifications,
    organizations,
    subscriptions,
    tickets,
    users,
)

api_v1_router = APIRouter(prefix="/api/v1")

api_v1_router.include_router(auth.router)
api_v1_router.include_router(organizations.router)
api_v1_router.include_router(users.router)
api_v1_router.include_router(tickets.router)
api_v1_router.include_router(customers.router)
api_v1_router.include_router(knowledge.router)
api_v1_router.include_router(ai.router)
api_v1_router.include_router(automation.router)
api_v1_router.include_router(analytics.router)
api_v1_router.include_router(notifications.router)
api_v1_router.include_router(subscriptions.router)
api_v1_router.include_router(integrations.router)
api_v1_router.include_router(admin.router)
