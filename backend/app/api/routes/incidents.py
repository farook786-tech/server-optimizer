from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Body, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession
from backend.app.core.database import get_db
from backend.app.core.security import get_optional_auth_context
from backend.app.models.incident import IncidentSeverity, MaintenanceWindow
from backend.app.services.incident_replay_service import IncidentReplayService
from backend.app.services.incident_service import IncidentIntelligenceService

router = APIRouter(prefix="/incidents", tags=["Incident Intelligence & Timelines"])


class CreateIncidentPayload(BaseModel):
    server_id: str
    title: str
    summary: str
    severity: IncidentSeverity = IncidentSeverity.P2_HIGH
    dedup_key: Optional[str] = None


@router.get("", response_model=List[Dict[str, Any]])
async def list_incidents(
    status: Optional[str] = Query(None, description="Filter by status (OPEN, INVESTIGATING, MITIGATED, RESOLVED)"),
    ctx: Optional[Dict[str, Any]] = Depends(get_optional_auth_context),
    db: AsyncSession = Depends(get_db),
) -> List[Dict[str, Any]]:
    incidents = await IncidentIntelligenceService.list_incidents(
        db, status=status, organization_id=ctx["org_id"] if ctx else None
    )
    return [i.to_dict() for i in incidents]


@router.post("", response_model=Dict[str, Any], status_code=status.HTTP_201_CREATED)
async def create_incident(
    payload: CreateIncidentPayload,
    ctx: Optional[Dict[str, Any]] = Depends(get_optional_auth_context),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    dedup_key = payload.dedup_key or f"{payload.server_id}:{payload.title.lower()}"
    inc, created = await IncidentIntelligenceService.create_or_deduplicate_incident(
        db,
        server_id=payload.server_id,
        title=payload.title,
        summary=payload.summary,
        dedup_key=dedup_key,
        severity=payload.severity,
        organization_id=ctx["org_id"] if ctx else None,
    )
    return {"created": created, "incident": inc.to_dict()}


class MaintenanceWindowPayload(BaseModel):
    name: str
    target_hostname: Optional[str] = None
    reason: Optional[str] = None
    starts_at: datetime
    ends_at: datetime


@router.get("/maintenance-windows", response_model=List[Dict[str, Any]])
async def list_maintenance_windows(db: AsyncSession = Depends(get_db)) -> List[Dict[str, Any]]:
    rows = (await db.execute(select(MaintenanceWindow).order_by(desc(MaintenanceWindow.starts_at)))).scalars().all()
    return [r.to_dict() for r in rows]


@router.post("/maintenance-windows", response_model=Dict[str, Any], status_code=status.HTTP_201_CREATED)
async def create_maintenance_window(
    payload: MaintenanceWindowPayload,
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    mw = MaintenanceWindow(
        name=payload.name,
        target_hostname=payload.target_hostname,
        reason=payload.reason,
        starts_at=payload.starts_at,
        ends_at=payload.ends_at,
    )
    db.add(mw)
    await db.flush()
    return mw.to_dict()


@router.get("/{incident_id}", response_model=Dict[str, Any])
async def get_incident(
    incident_id: str,
    ctx: Optional[Dict[str, Any]] = Depends(get_optional_auth_context),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    details = await IncidentIntelligenceService.get_incident_details(db, incident_id)
    if not details or (ctx and details["incident"].get("organization_id") != ctx["org_id"]):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Incident not found")
    return details


@router.post("/{incident_id}/acknowledge", response_model=Dict[str, Any])
async def acknowledge_incident(
    incident_id: str,
    actor: str = Body("lead-sre", embed=True),
    ctx: Optional[Dict[str, Any]] = Depends(get_optional_auth_context),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    details = await IncidentIntelligenceService.get_incident_details(db, incident_id)
    if not details or (ctx and details["incident"].get("organization_id") != ctx["org_id"]):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Incident not found")
    inc = await IncidentIntelligenceService.acknowledge_incident(db, incident_id, actor=actor)
    return inc.to_dict()


@router.post("/{incident_id}/assign", response_model=Dict[str, Any])
async def assign_incident(
    incident_id: str,
    assignee: str = Body(..., embed=True),
    actor: str = Body("lead-sre", embed=True),
    ctx: Optional[Dict[str, Any]] = Depends(get_optional_auth_context),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    details = await IncidentIntelligenceService.get_incident_details(db, incident_id)
    if not details or (ctx and details["incident"].get("organization_id") != ctx["org_id"]):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Incident not found")
    inc = await IncidentIntelligenceService.assign_incident(db, incident_id, assignee=assignee, actor=actor)
    return inc.to_dict()


@router.post("/{incident_id}/resolve", response_model=Dict[str, Any])
async def resolve_incident(
    incident_id: str,
    actor: str = Body("lead-sre", embed=True),
    resolution_note: str = Body("", embed=True),
    ctx: Optional[Dict[str, Any]] = Depends(get_optional_auth_context),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    details = await IncidentIntelligenceService.get_incident_details(db, incident_id)
    if not details or (ctx and details["incident"].get("organization_id") != ctx["org_id"]):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Incident not found")
    inc = await IncidentIntelligenceService.resolve_incident(db, incident_id, actor=actor, resolution_note=resolution_note)
    return inc.to_dict()


@router.get("/{incident_id}/postmortem", response_model=Dict[str, Any])
async def get_incident_postmortem(
    incident_id: str,
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    pm = await IncidentIntelligenceService.generate_postmortem(db, incident_id)
    if not pm:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Incident not found")
    return pm


@router.get("/{incident_id}/replay", response_model=Dict[str, Any])
async def replay_incident(
    incident_id: str,
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    replay = await IncidentReplayService.generate_incident_replay(db, incident_id)
    if not replay:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Incident not found for replay")
    return replay
