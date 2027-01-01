import csv
import io
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Body, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession
from backend.app.api.routes.saas import _build_minimal_pdf
from backend.app.api.routes.agent import verify_agent_auth
from backend.app.core.database import get_db
from backend.app.core.security import get_optional_auth_context, redact_sensitive_data, require_roles
from backend.app.models.audit import AuditLog
from backend.app.models.cybershield import SecurityEvent, SecurityPolicy
from backend.app.models.incident import Incident, IncidentEvent
from backend.app.models.observability import TelemetrySample
from backend.app.models.server import Server
from backend.app.monitoring.host_collector import host_collector
from backend.app.services.cybershield_service import CyberShieldEngine, sanitize_untrusted_text
from backend.app.services.digital_twin_service import DigitalTwinService
from backend.app.services.telemetry_buffer import telemetry_buffer

router = APIRouter(prefix="/cybershield", tags=["Orion CyberShield (AIOps + SecOps)"])


class SecurityEventIngestPayload(BaseModel):
    server_id: Optional[str] = None
    hostname: str
    event_type: str
    evidence: Dict[str, Any] = Field(default_factory=dict)


class SecurityPolicyPayload(BaseModel):
    name: str = "Default CyberShield Policy"
    auth_failure_threshold: int = Field(default=5, ge=2, le=100)
    fim_directories: List[str] = Field(default_factory=list)
    suspicious_process_indicators: List[str] = Field(default_factory=list)
    antivirus_provider: str = Field(default="none", pattern="^(none|clamav|microsoft_defender)$")


def _remote_scanner_status():
    # The SaaS backend cannot inspect scanners installed on customer hosts.
    return {name: {"available": False, "status": "UNVERIFIED", "detail": "Enrolled-host scanner integration not connected."}
            for name in ("clamav", "microsoft_defender")}


def _scope_stmt(stmt, model, ctx: Optional[Dict[str, Any]]):
    if ctx:
        return stmt.where(model.organization_id == ctx["org_id"])
    return stmt.where(model.organization_id.is_(None))


@router.get("/overview", response_model=Dict[str, Any])
async def cybershield_overview(
    ctx: Optional[Dict[str, Any]] = Depends(get_optional_auth_context),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    events = (
        await db.execute(_scope_stmt(select(SecurityEvent), SecurityEvent, ctx).order_by(desc(SecurityEvent.detected_at)).limit(50))
    ).scalars().all()
    ev_dicts = [e.to_dict() for e in events]
    open_ev = [e for e in ev_dicts if e["status"] not in ("RESOLVED", "FALSE_POSITIVE")]
    confirmed = sum(1 for e in open_ev if e["classification"] == "CONFIRMED_THREAT")
    suspicious = sum(1 for e in open_ev if e["classification"] == "SUSPICIOUS")
    infra_anom = sum(1 for e in open_ev if e["classification"] == "INFRASTRUCTURE_ANOMALY")
    risk_score = round(max((e["risk_score"] for e in open_ev), default=0.0), 1) if ev_dicts else None
    av_status = _remote_scanner_status()
    return {
        "brand": "Orion CyberShield",
        "tagline": "Monitor. Predict. Protect. Explain.",
        "read_only_mode": True,
        "security_risk_score": risk_score,
        "counts": {
            "total": len(ev_dicts),
            "open": len(open_ev),
            "confirmed_threats": confirmed,
            "suspicious": suspicious,
            "infrastructure_anomalies": infra_anom,
        },
        "antivirus_status": av_status,
        "recent_events": ev_dicts[:10],
    }


@router.get("/events", response_model=List[Dict[str, Any]])
async def list_security_events(
    classification: Optional[str] = Query(None),
    event_status: Optional[str] = Query(None, alias="status"),
    ctx: Optional[Dict[str, Any]] = Depends(get_optional_auth_context),
    db: AsyncSession = Depends(get_db),
) -> List[Dict[str, Any]]:
    stmt = _scope_stmt(select(SecurityEvent), SecurityEvent, ctx).order_by(desc(SecurityEvent.detected_at)).limit(100)
    if classification:
        stmt = stmt.where(SecurityEvent.classification == classification.upper())
    if event_status:
        stmt = stmt.where(SecurityEvent.status == event_status.upper())
    return [e.to_dict() for e in (await db.execute(stmt)).scalars().all()]


@router.post("/events", response_model=Dict[str, Any], status_code=status.HTTP_201_CREATED)
async def ingest_security_event(
    payload: SecurityEventIngestPayload,
    ctx: Optional[Dict[str, Any]] = Depends(require_roles("owner", "admin", "sre", "operator")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    return await _record_security_event(payload, ctx["org_id"], ctx["email"], db)


@router.post("/agent/events", response_model=Dict[str, Any], status_code=status.HTTP_201_CREATED)
async def ingest_agent_security_event(
    payload: SecurityEventIngestPayload,
    org_id: Optional[str] = Depends(verify_agent_auth),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    if not org_id:
        raise HTTPException(status_code=401, detail="Organization agent key required")
    return await _record_security_event(payload, org_id, "agent", db)


async def _record_security_event(payload, org_id, actor, db):
    if not payload.server_id:
        raise HTTPException(status_code=400, detail="Enrolled server_id required")
    server = (await db.execute(select(Server).where(
        Server.id == payload.server_id, Server.organization_id == org_id
    ))).scalar_one_or_none()
    if not server:
        raise HTTPException(status_code=404, detail="Enrolled server not found")
    if payload.event_type.upper() == "MALWARE_CONFIRMED":
        raise HTTPException(status_code=422, detail="Verified host scanner integration required for confirmed malware")
    ctx = {"org_id": org_id}
    policy = (
        await db.execute(_scope_stmt(select(SecurityPolicy), SecurityPolicy, ctx).order_by(desc(SecurityPolicy.created_at)))
    ).scalars().first()
    threshold = policy.auth_failure_threshold if policy else 5
    custom_ind = policy.suspicious_process_indicators if policy else []

    verdict = CyberShieldEngine.classify_security_signal(
        event_type=payload.event_type,
        evidence=payload.evidence,
        auth_failure_threshold=threshold,
        custom_indicators=custom_ind,
    )
    ev = SecurityEvent(
        organization_id=org_id,
        server_id=payload.server_id,
        hostname=sanitize_untrusted_text(server.hostname, 255),
        event_type=payload.event_type.upper(),
        classification=verdict["classification"],
        severity=verdict["severity"],
        risk_score=verdict["risk_score"],
        confidence=verdict["confidence"],
        title=verdict["title"],
        summary=verdict["summary"],
        evidence=redact_sensitive_data(payload.evidence),
        business_impact=verdict["business_impact"],
        recommended_investigation=verdict["recommended_investigation"],
        safe_recovery=verdict["safe_recovery"],
    )
    db.add(ev)
    await db.flush()
    db.add(
        AuditLog(
            organization_id=org_id,
            actor=actor,
            action=f"CYBERSHIELD_EVENT:{ev.event_type}",
            resource_type="security_event",
            resource_id=ev.id,
            details={"hostname": ev.hostname, "classification": ev.classification, "risk_score": ev.risk_score},
        )
    )
    await db.flush()
    await db.refresh(ev)
    return ev.to_dict()


@router.post("/events/{event_id}/status", response_model=Dict[str, Any])
async def update_security_event_status(
    event_id: str,
    new_status: str = Body(..., embed=True, pattern="^(OPEN|INVESTIGATING|RESOLVED|FALSE_POSITIVE)$"),
    ctx: Optional[Dict[str, Any]] = Depends(require_roles("owner", "admin", "sre", "operator")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    ev = (await db.execute(select(SecurityEvent).where(SecurityEvent.id == event_id))).scalar_one_or_none()
    if not ev or (ctx and ev.organization_id != ctx["org_id"]) or (not ctx and ev.organization_id is not None):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Security event not found")
    ev.status = new_status
    db.add(
        AuditLog(
            organization_id=ev.organization_id,
            actor=ctx["email"] if ctx else "operator",
            action=f"CYBERSHIELD_STATUS:{new_status}",
            resource_type="security_event",
            resource_id=ev.id,
        )
    )
    await db.flush()
    await db.refresh(ev)
    return ev.to_dict()


@router.get("/doctor", response_model=Dict[str, Any])
async def run_security_doctor(
    server_id: Optional[str] = Query(None),
    ctx: Optional[Dict[str, Any]] = Depends(get_optional_auth_context),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    target = None
    if ctx:
        org_servers = list(
            (await db.execute(select(Server).where(Server.organization_id == ctx["org_id"]))).scalars().all()
        )
        target = next((s for s in org_servers if s.id == server_id or s.hostname == server_id), None) if server_id else (org_servers[0] if org_servers else None)
        if server_id and not target:
            raise HTTPException(status_code=404, detail="Server not found")
        telemetry = (
            (telemetry_buffer._latest_by_host.get(target.id))
            if target
            else None
        )
        hostname = target.hostname if target else None
        is_stale = target.is_heartbeat_expired() if target else True
    else:
        telemetry = telemetry_buffer.latest_telemetry
        hostname = telemetry.get("hostname") if telemetry else host_collector.hostname
        is_stale, _ = telemetry_buffer.is_stale(hostname, timeout_seconds=30)

    event_stmt = _scope_stmt(select(SecurityEvent), SecurityEvent, ctx)
    if ctx:
        event_stmt = event_stmt.where(SecurityEvent.server_id == (target.id if target else ""))
    ev_rows = (await db.execute(event_stmt.limit(100))).scalars().all()
    av_status = _remote_scanner_status()
    return CyberShieldEngine.build_security_doctor_report(
        hostname=hostname,
        telemetry=telemetry,
        security_events=[e.to_dict() for e in ev_rows],
        av_status=av_status,
        is_agent_stale=is_stale,
    )


@router.get("/policies", response_model=List[Dict[str, Any]])
async def list_security_policies(
    ctx: Optional[Dict[str, Any]] = Depends(get_optional_auth_context),
    db: AsyncSession = Depends(get_db),
) -> List[Dict[str, Any]]:
    rows = (await db.execute(_scope_stmt(select(SecurityPolicy), SecurityPolicy, ctx))).scalars().all()
    return [r.to_dict() for r in rows]


@router.post("/policies", response_model=Dict[str, Any], status_code=status.HTTP_201_CREATED)
async def create_security_policy(
    payload: SecurityPolicyPayload,
    ctx: Optional[Dict[str, Any]] = Depends(require_roles("owner", "admin", "sre", "operator")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    # Enforce read_only_mode=True and auto_contain_enabled=False in public beta
    policy = SecurityPolicy(
        organization_id=ctx["org_id"] if ctx else None,
        name=sanitize_untrusted_text(payload.name, 128),
        auth_failure_threshold=payload.auth_failure_threshold,
        fim_directories=payload.fim_directories,
        suspicious_process_indicators=payload.suspicious_process_indicators,
        antivirus_provider=payload.antivirus_provider,
        read_only_mode=True,
        auto_contain_enabled=False,
    )
    db.add(policy)
    await db.flush()
    return policy.to_dict()


@router.get("/scanners/status", response_model=Dict[str, Any])
async def get_scanner_status(
    ctx: Optional[Dict[str, Any]] = Depends(get_optional_auth_context),
) -> Dict[str, Any]:
    return _remote_scanner_status()


@router.post("/scanners/scan", response_model=Dict[str, Any])
async def run_authorized_av_scan(
    provider: str = Body(..., embed=True, pattern="^(clamav|microsoft_defender)$"),
    target_path: str = Body("logs", embed=True),
    server_id: Optional[str] = Body(None, embed=True),
    ctx: Dict[str, Any] = Depends(require_roles("owner", "admin", "sre", "operator")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Fail closed until scans can execute on the enrolled customer host."""
    if not server_id or not server_id.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="server_id is required to bind antivirus scans to an enrolled host.",
        )

    target_server = (
        await db.execute(
            select(Server).where(
                Server.id == server_id.strip(),
                Server.organization_id == ctx["org_id"],
            )
        )
    ).scalar_one_or_none()
    if not target_server:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Enrolled host not found for this organization.",
        )

    if target_path != "logs":
        raise HTTPException(status_code=400, detail="Unsupported scan target")
    # Never scan the shared backend filesystem on behalf of a customer.
    raise HTTPException(status_code=501, detail="Remote host antivirus scanning is not connected in this beta")


@router.post("/digital-twin/simulate-isolation", response_model=Dict[str, Any])
async def simulate_isolation_impact(
    node_id: str = Body(..., embed=True),
    ctx: Optional[Dict[str, Any]] = Depends(get_optional_auth_context),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Non-destructive what-if simulator estimating impact of isolating a node."""
    allowed_server_ids = None
    if ctx:
        allowed_server_ids = list(
            (await db.execute(select(Server.id).where(Server.organization_id == ctx["org_id"]))).scalars().all()
        )
        graph = await DigitalTwinService.get_topology_graph(db, allowed_server_ids=allowed_server_ids)
        if node_id not in {n["id"] for n in graph["nodes"]}:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Topology node not found")

    blast = await DigitalTwinService.calculate_blast_radius(db, node_id, allowed_server_ids=allowed_server_ids)
    return {
        "is_simulation": True,
        "simulation_notice": "SIMULATED ESTIMATE — no server or service was modified or isolated.",
        **blast,
        "recommended_containment_priority": "HIGH" if blast["blast_radius_score"] >= 50 else "MEDIUM",
    }


@router.get("/incident-replay/{incident_id}", response_model=Dict[str, Any])
async def get_dual_mode_incident_replay(
    incident_id: str,
    mode: str = Query("technical", pattern="^(technical|business)$"),
    ctx: Optional[Dict[str, Any]] = Depends(get_optional_auth_context),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Dual-mode Orion AI Incident Replay combining infrastructure telemetry, security events & actions."""
    inc = (await db.execute(select(Incident).where(Incident.id == incident_id))).scalar_one_or_none()
    if not inc or (ctx and inc.organization_id != ctx["org_id"]) or (not ctx and inc.organization_id is not None):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Incident not found")

    inc_events = (
        await db.execute(select(IncidentEvent).where(IncidentEvent.incident_id == incident_id).order_by(IncidentEvent.occurred_at))
    ).scalars().all()
    sec_events = (
        await db.execute(_scope_stmt(select(SecurityEvent), SecurityEvent, ctx).where(SecurityEvent.server_id == inc.server_id).order_by(SecurityEvent.detected_at))
    ).scalars().all()
    tel_samples = (
        await db.execute(
            _scope_stmt(select(TelemetrySample), TelemetrySample, ctx)
            .where(TelemetrySample.server_id == inc.server_id)
            .order_by(desc(TelemetrySample.recorded_at))
            .limit(10)
        )
    ).scalars().all()
    audit_rows = (
        await db.execute(
            _scope_stmt(select(AuditLog), AuditLog, ctx)
            .where(AuditLog.resource_id.in_([incident_id, inc.server_id, *[e.id for e in sec_events]]))
            .order_by(desc(AuditLog.created_at))
            .limit(10)
        )
    ).scalars().all()

    timeline = (
        [
            {"timestamp": e.occurred_at.isoformat(), "source": "infrastructure", "type": e.event_type, "summary": e.description, "evidence": e.evidence}
            for e in inc_events
        ]
        + [
            {"timestamp": s.detected_at.isoformat(), "source": "cybershield", "type": s.event_type, "summary": s.title, "classification": s.classification, "evidence": s.evidence}
            for s in sec_events
        ]
        + [
            {"timestamp": t.recorded_at.isoformat(), "source": "telemetry", "type": "TELEMETRY_SAMPLE", "summary": f"CPU {t.cpu_percent}%, Mem {t.memory_percent}%, Disk {t.disk_percent}%", "data_source": t.data_source}
            for t in tel_samples
        ]
        + [
            {"timestamp": a.created_at.isoformat(), "source": "audit", "type": a.action, "summary": f"Admin action by {a.actor}: {a.action}", "status": a.status}
            for a in audit_rows
        ]
    )
    timeline.sort(key=lambda x: x["timestamp"])

    if mode == "business":
        return {
            "mode": "business",
            "incident_id": inc.id,
            "headline": inc.title,
            "status": inc.status,
            "plain_english_summary": (
                f"Our monitoring correlated {len(inc_events)} infrastructure event(s), {len(sec_events)} security signal(s), "
                f"{len(tel_samples)} telemetry sample(s), and {len(audit_rows)} admin action(s). "
                f"Current incident status is {inc.status}. No automatic destructive actions were taken."
            ),
            "timeline_steps": [f"{i+1}. [{t['source'].title()}] {t['summary']}" for i, t in enumerate(timeline)],
        }

    return {
        "mode": "technical",
        "incident_id": inc.id,
        "title": inc.title,
        "severity": inc.severity,
        "status": inc.status,
        "total_correlated_events": len(timeline),
        "timeline": timeline,
    }


@router.get("/reports/export")
async def export_security_report(
    format: str = Query("csv", pattern="^(csv|pdf)$"),
    ctx: Optional[Dict[str, Any]] = Depends(get_optional_auth_context),
    db: AsyncSession = Depends(get_db),
) -> Response:
    events = (
        await db.execute(_scope_stmt(select(SecurityEvent), SecurityEvent, ctx).order_by(desc(SecurityEvent.detected_at)).limit(100))
    ).scalars().all()

    if format == "csv":
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow(["Detected At", "Hostname", "Event Type", "Classification", "Severity", "Risk Score", "Status", "Title"])
        for e in events:
            writer.writerow([e.detected_at.isoformat(), e.hostname, e.event_type, e.classification, e.severity, e.risk_score, e.status, e.title])
        return Response(
            content=out.getvalue(),
            media_type="text/csv",
            headers={"Content-Disposition": "attachment; filename=orion-cybershield-report.csv"},
        )

    lines = [
        "InfraMind by VMAKITEC - Orion CyberShield Security Report",
        f"Generated: {datetime.now(timezone.utc).isoformat()}",
        f"Total Security Events: {len(events)}",
        "Mode: Read-Only Monitoring (Public Beta)",
        "--- Events ---",
    ]
    for e in events[:20]:
        lines.append(f"[{e.severity}] {e.hostname} | {e.classification} | {e.title} ({e.status})")

    return Response(
        content=_build_minimal_pdf(lines),
        media_type="application/pdf",
        headers={"Content-Disposition": "attachment; filename=orion-cybershield-report.pdf"},
    )
