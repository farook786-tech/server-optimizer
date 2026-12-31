from typing import Any, Dict, Optional
from fastapi import APIRouter, Depends
from backend.app.core.security import get_optional_auth_context
from backend.app.services.observability_service import observability_service

router = APIRouter(prefix="/system", tags=["Platform Self-Observability"])


@router.get("/metrics", response_model=Dict[str, Any])
async def get_system_observability_metrics(
    ctx: Optional[Dict[str, Any]] = Depends(get_optional_auth_context),
) -> Dict[str, Any]:
    """
    Self-Observability endpoint:
    Returns API request latencies (P50/P95/P99), error rates, DB pool stats, and buffer depths.
    """
    return observability_service.get_system_metrics()
