"""Live computed analytics and CSV report export endpoints."""

from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import AuthContext, require_roles
from app.core.database import get_db
from app.core.permissions import RoleName
from app.services.analytics import compute_organization_analytics, export_tickets_csv

router = APIRouter(prefix="/analytics", tags=["Analytics"])


@router.get("/overview")
async def get_analytics_overview(
    start_date: Optional[datetime] = Query(default=None),
    end_date: Optional[datetime] = Query(default=None),
    ctx: AuthContext = Depends(
        require_roles(RoleName.ORG_OWNER.value, RoleName.SUPPORT_MANAGER.value, RoleName.SUPPORT_AGENT.value)
    ),
    db: AsyncSession = Depends(get_db),
) -> dict:
    assert ctx.organization_id is not None
    return await compute_organization_analytics(db, ctx.organization_id, start_date=start_date, end_date=end_date)


@router.get("/agents")
async def get_agent_performance(
    ctx: AuthContext = Depends(require_roles(RoleName.ORG_OWNER.value, RoleName.SUPPORT_MANAGER.value)),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    assert ctx.organization_id is not None
    data = await compute_organization_analytics(db, ctx.organization_id)
    return data["agent_workload"]


@router.get("/distributions")
async def get_distributions(
    ctx: AuthContext = Depends(require_roles(RoleName.ORG_OWNER.value, RoleName.SUPPORT_MANAGER.value)),
    db: AsyncSession = Depends(get_db),
) -> dict:
    assert ctx.organization_id is not None
    data = await compute_organization_analytics(db, ctx.organization_id)
    return {
        "category_distribution": data["category_distribution"],
        "sentiment_distribution": data["sentiment_distribution"],
        "daily_volume": data["daily_volume"],
    }


@router.get("/export")
async def export_analytics_csv(
    ctx: AuthContext = Depends(require_roles(RoleName.ORG_OWNER.value, RoleName.SUPPORT_MANAGER.value)),
    db: AsyncSession = Depends(get_db),
) -> Response:
    assert ctx.organization_id is not None
    csv_text = await export_tickets_csv(db, ctx.organization_id)
    return Response(
        content=csv_text,
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="supportpilot-tickets-report.csv"'},
    )
