from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
import uuid
from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import desc, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from backend.app.core.database import get_db
from backend.app.core.security import get_optional_auth_context, redact_sensitive_data, validate_outbound_url
from backend.app.models.observability import (
    DeploymentEvent,
    ObservabilityLog,
    TelemetrySample,
    TraceSpan,
)
from backend.app.monitoring.discovery import InfrastructureDiscoveryService

router = APIRouter(prefix="/observability", tags=["Enterprise Observability & Discovery"])


class LogIngestPayload(BaseModel):
    service_name: str
    hostname: str
    level: str = "INFO"
    message: str
    trace_id: Optional[str] = None
    correlation_id: Optional[str] = None
    attributes: Optional[Dict[str, Any]] = Field(default_factory=dict)


class TraceSpanIngestPayload(BaseModel):
    trace_id: str
    span_id: Optional[str] = None
    parent_span_id: Optional[str] = None
    service_name: str
    operation_name: str
    duration_ms: float
    status_code: str = "OK"
    attributes: Optional[Dict[str, Any]] = Field(default_factory=dict)


class DeploymentIngestPayload(BaseModel):
    service_name: str
    version: str
    environment: str = "production"
    deployed_by: str = "ci-cd"
    commit_sha: Optional[str] = None
    change_summary: Optional[str] = None


@router.get("/discovery", response_model=Dict[str, Any])
async def discover_infrastructure() -> Dict[str, Any]:
    """Discover real host, container, GPU, Kubernetes, database, and cache targets."""
    return await InfrastructureDiscoveryService.get_full_discovery_inventory()


@router.get("/probe-http", response_model=Dict[str, Any])
async def probe_http_application(url: str = Query(..., description="HTTP/HTTPS URL to probe")) -> Dict[str, Any]:
    """Live HTTP endpoint health & latency probe with SSRF protection."""
    safe_url = validate_outbound_url(url)
    return await InfrastructureDiscoveryService.probe_http_endpoint(safe_url)


@router.post("/logs", response_model=Dict[str, Any], status_code=status.HTTP_201_CREATED)
async def ingest_log(
    payload: LogIngestPayload,
    ctx: Optional[Dict[str, Any]] = Depends(get_optional_auth_context),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    entry = ObservabilityLog(
        organization_id=ctx["org_id"] if ctx else None,
        service_name=payload.service_name,
        hostname=payload.hostname,
        level=payload.level.upper(),
        message=payload.message,
        trace_id=payload.trace_id,
        correlation_id=payload.correlation_id,
        attributes=redact_sensitive_data(payload.attributes or {}),
    )
    db.add(entry)
    await db.flush()
    return entry.to_dict()


@router.get("/logs", response_model=List[Dict[str, Any]])
async def search_logs(
    q: Optional[str] = Query(None, description="Search message, service, or trace_id"),
    level: Optional[str] = Query(None),
    service: Optional[str] = Query(None),
    limit: int = Query(100, ge=1, le=500),
    ctx: Optional[Dict[str, Any]] = Depends(get_optional_auth_context),
    db: AsyncSession = Depends(get_db),
) -> List[Dict[str, Any]]:
    stmt = select(ObservabilityLog).order_by(desc(ObservabilityLog.timestamp)).limit(limit)
    if ctx:
        stmt = stmt.where(
            or_(ObservabilityLog.organization_id == ctx["org_id"], ObservabilityLog.organization_id.is_(None))
        )
    if level:
        stmt = stmt.where(ObservabilityLog.level == level.upper())
    if service:
        stmt = stmt.where(ObservabilityLog.service_name == service)
    if q:
        pattern = f"%{q}%"
        stmt = stmt.where(
            or_(
                ObservabilityLog.message.ilike(pattern),
                ObservabilityLog.service_name.ilike(pattern),
                ObservabilityLog.trace_id.ilike(pattern),
                ObservabilityLog.correlation_id.ilike(pattern),
            )
        )
    rows = (await db.execute(stmt)).scalars().all()
    return [r.to_dict() for r in rows]


@router.post("/traces", response_model=Dict[str, Any], status_code=status.HTTP_201_CREATED)
async def ingest_trace_span(
    payload: TraceSpanIngestPayload,
    ctx: Optional[Dict[str, Any]] = Depends(get_optional_auth_context),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    span = TraceSpan(
        organization_id=ctx["org_id"] if ctx else None,
        trace_id=payload.trace_id,
        span_id=payload.span_id or uuid.uuid4().hex[:16],
        parent_span_id=payload.parent_span_id,
        service_name=payload.service_name,
        operation_name=payload.operation_name,
        duration_ms=payload.duration_ms,
        status_code=payload.status_code,
        attributes=redact_sensitive_data(payload.attributes or {}),
    )
    db.add(span)
    await db.flush()
    return span.to_dict()


@router.get("/traces", response_model=List[Dict[str, Any]])
async def list_traces(
    trace_id: Optional[str] = Query(None),
    service: Optional[str] = Query(None),
    limit: int = Query(100, ge=1, le=500),
    ctx: Optional[Dict[str, Any]] = Depends(get_optional_auth_context),
    db: AsyncSession = Depends(get_db),
) -> List[Dict[str, Any]]:
    stmt = select(TraceSpan).order_by(desc(TraceSpan.started_at)).limit(limit)
    if ctx:
        stmt = stmt.where(or_(TraceSpan.organization_id == ctx["org_id"], TraceSpan.organization_id.is_(None)))
    if trace_id:
        stmt = stmt.where(TraceSpan.trace_id == trace_id)
    if service:
        stmt = stmt.where(TraceSpan.service_name == service)
    rows = (await db.execute(stmt)).scalars().all()
    return [r.to_dict() for r in rows]


@router.post("/deployments", response_model=Dict[str, Any], status_code=status.HTTP_201_CREATED)
async def record_deployment(
    payload: DeploymentIngestPayload,
    ctx: Optional[Dict[str, Any]] = Depends(get_optional_auth_context),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    dep = DeploymentEvent(
        organization_id=ctx["org_id"] if ctx else None,
        service_name=payload.service_name,
        version=payload.version,
        environment=payload.environment,
        deployed_by=payload.deployed_by,
        commit_sha=payload.commit_sha,
        change_summary=payload.change_summary,
    )
    db.add(dep)
    await db.flush()
    return dep.to_dict()


@router.get("/deployments", response_model=List[Dict[str, Any]])
async def list_deployments(
    limit: int = Query(50, ge=1, le=200),
    ctx: Optional[Dict[str, Any]] = Depends(get_optional_auth_context),
    db: AsyncSession = Depends(get_db),
) -> List[Dict[str, Any]]:
    stmt = select(DeploymentEvent).order_by(desc(DeploymentEvent.deployed_at)).limit(limit)
    if ctx:
        stmt = stmt.where(
            or_(DeploymentEvent.organization_id == ctx["org_id"], DeploymentEvent.organization_id.is_(None))
        )
    rows = (await db.execute(stmt)).scalars().all()
    return [r.to_dict() for r in rows]


@router.get("/history", response_model=List[Dict[str, Any]])
async def get_historical_telemetry(
    hostname: Optional[str] = Query(None),
    limit: int = Query(100, ge=1, le=1000),
    ctx: Optional[Dict[str, Any]] = Depends(get_optional_auth_context),
    db: AsyncSession = Depends(get_db),
) -> List[Dict[str, Any]]:
    """Query persistent historical telemetry samples."""
    stmt = select(TelemetrySample).order_by(desc(TelemetrySample.recorded_at)).limit(limit)
    if ctx:
        stmt = stmt.where(
            or_(TelemetrySample.organization_id == ctx["org_id"], TelemetrySample.organization_id.is_(None))
        )
    if hostname:
        stmt = stmt.where(TelemetrySample.hostname == hostname)
    rows = (await db.execute(stmt)).scalars().all()
    return [r.to_dict() for r in rows]


@router.get("/correlate/{identifier}", response_model=Dict[str, Any])
async def correlate_by_identifier(
    identifier: str,
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Correlate logs and trace spans sharing a trace_id or correlation_id."""
    logs = (
        await db.execute(
            select(ObservabilityLog)
            .where(or_(ObservabilityLog.trace_id == identifier, ObservabilityLog.correlation_id == identifier))
            .order_by(ObservabilityLog.timestamp)
        )
    ).scalars().all()
    spans = (
        await db.execute(
            select(TraceSpan)
            .where(TraceSpan.trace_id == identifier)
            .order_by(TraceSpan.started_at)
        )
    ).scalars().all()
    return {
        "identifier": identifier,
        "logs": [l.to_dict() for l in logs],
        "spans": [s.to_dict() for s in spans],
    }
