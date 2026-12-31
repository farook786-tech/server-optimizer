import asyncio
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Body, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from backend.app.core.database import get_db
from backend.app.core.config import settings
from backend.app.core.security import get_optional_auth_context
from backend.app.models.audit import AuditLog
from backend.app.models.server import Server
from backend.app.models.tenant import Organization
from backend.app.monitoring.host_collector import host_collector
from backend.app.services.recommendation_service import RecommendationEngine
from backend.app.services.telemetry_buffer import telemetry_buffer

router = APIRouter(prefix="/recommendations", tags=["Optimization & Action Approvals"])

_GLOBAL_KILL_SWITCH = False


@router.get("/kill-switch", response_model=Dict[str, Any])
async def get_kill_switch_status(
    ctx: Optional[Dict[str, Any]] = Depends(get_optional_auth_context),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    if ctx:
        org = (await db.execute(select(Organization).where(Organization.id == ctx["org_id"]))).scalar_one_or_none()
        return {"automation_kill_switch": bool(org.automation_kill_switch) if org else False}
    return {"automation_kill_switch": _GLOBAL_KILL_SWITCH}


@router.post("/kill-switch", response_model=Dict[str, Any])
async def toggle_kill_switch(
    enabled: bool = Body(..., embed=True),
    actor: str = Body("lead-sre", embed=True),
    ctx: Optional[Dict[str, Any]] = Depends(get_optional_auth_context),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    global _GLOBAL_KILL_SWITCH
    if ctx:
        org = (await db.execute(select(Organization).where(Organization.id == ctx["org_id"]))).scalar_one_or_none()
        if org:
            org.automation_kill_switch = enabled
    else:
        _GLOBAL_KILL_SWITCH = enabled
    db.add(
        AuditLog(
            organization_id=ctx["org_id"] if ctx else None,
            actor=ctx["email"] if ctx else actor,
            action="AUTOMATION_KILL_SWITCH_TOGGLED",
            resource_type="automation",
            details={"enabled": enabled},
        )
    )
    await db.flush()
    return {"automation_kill_switch": enabled}


@router.get("", response_model=List[Dict[str, Any]])
async def list_recommendations(
    server_id: Optional[str] = Query(None, description="Filter by server ID"),
    ctx: Optional[Dict[str, Any]] = Depends(get_optional_auth_context),
    db: AsyncSession = Depends(get_db),
) -> List[Dict[str, Any]]:
    """List recommendations scoped to the authenticated organization (or local host in dev mode)."""
    if ctx:
        org_servers = (
            await db.execute(select(Server.id).where(Server.organization_id == ctx["org_id"]))
        ).scalars().all()
        recs = await RecommendationEngine.list_recommendations(
            db, server_id=server_id, allowed_server_ids=list(org_servers)
        )
        return [r.to_dict() for r in recs]

    # Local dev mode without JWT: proactively evaluate primary host telemetry
    live = telemetry_buffer.latest_telemetry or await asyncio.to_thread(host_collector.collect_live_telemetry, True)
    top_proc = (live.get("top_processes") or [None])[0]
    await RecommendationEngine.generate_recommendations(
        db,
        server_id=server_id or live["hostname"],
        cpu_utilization=live["cpu"]["utilization_percent"],
        memory_utilization=live["memory"]["utilization_percent"],
        disk_utilization=live["disk"]["utilization_percent"],
        top_process=top_proc
    )

    recs = await RecommendationEngine.list_recommendations(db, server_id=server_id)
    return [r.to_dict() for r in recs]


@router.post("/{recommendation_id}/approve", response_model=Dict[str, Any])
async def approve_recommendation(
    recommendation_id: str,
    approver: str = Query("sre-operator", description="Authorizing engineer username"),
    dry_run: bool = Query(False, description="Validate policy & pre-checks without mutating state"),
    ctx: Optional[Dict[str, Any]] = Depends(get_optional_auth_context),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """
    Approve and execute a remediation action with verification.
    Level 2 (Human Approval) -> Level 3 (Controlled Automation Execution).
    """
    kill_active = _GLOBAL_KILL_SWITCH
    if ctx:
        org = (await db.execute(select(Organization).where(Organization.id == ctx["org_id"]))).scalar_one_or_none()
        kill_active = bool(org.automation_kill_switch) if org else False

    if kill_active and not dry_run:
        raise HTTPException(
            status_code=status.HTTP_423_LOCKED,
            detail="Emergency automation kill switch is ACTIVE. Execution blocked.",
        )

    # The hosted service has no verified remote execution/verification channel.
    # Do not mark an action as executed against the control-plane host instead.
    if settings.is_production and not dry_run:
        raise HTTPException(status_code=403, detail="Hosted beta supports advisory recommendations and dry runs only")
    allowed_server_ids = None
    if ctx:
        allowed_server_ids = list(
            (await db.execute(select(Server.id).where(Server.organization_id == ctx["org_id"]))).scalars().all()
        )
    rec = await RecommendationEngine.approve_and_execute_recommendation(
        db,
        recommendation_id=recommendation_id,
        approver=ctx["email"] if ctx else approver,
        dry_run=dry_run,
        allowed_server_ids=allowed_server_ids,
    )
    if not rec:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Recommendation not found")
    if isinstance(rec, dict):
        return rec
    return rec.to_dict()
