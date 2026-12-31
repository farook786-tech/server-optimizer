from typing import Any, Dict, Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from backend.app.core.database import get_db
from backend.app.core.security import get_optional_auth_context
from backend.app.services.business_impact_service import BusinessImpactService

router = APIRouter(prefix="/analytics", tags=["Business Impact & Executive Analytics"])


@router.get("/business-impact", response_model=Dict[str, Any])
async def get_business_impact(
    window_days: int = Query(30, ge=1, le=365),
    hourly_cost_usd: Optional[float] = Query(None, ge=0.0),
    sla_target: Optional[float] = Query(None, ge=90.0, le=100.0),
    ctx: Optional[Dict[str, Any]] = Depends(get_optional_auth_context),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Executive SLA/SLO, error budget, MTTD/MTTR, and configured business impact report."""
    return await BusinessImpactService.compute_executive_summary(
        db,
        organization_id=ctx["org_id"] if ctx else None,
        window_days=window_days,
        configured_hourly_cost_usd=hourly_cost_usd,
        configured_sla_target=sla_target,
    )
