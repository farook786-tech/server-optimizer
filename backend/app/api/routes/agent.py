from datetime import datetime, timezone
import hmac
from typing import Any, Dict, Optional
from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from backend.app.core.config import settings
from backend.app.core.database import get_db
from backend.app.core.security import hash_api_key
from backend.app.models.incident import IncidentSeverity, MaintenanceWindow
from backend.app.models.observability import TelemetrySample
from backend.app.models.server import Server
from backend.app.models.tenant import AgentApiKey, UsageMetric
from backend.app.schemas.server import ServerCreate, ServerHeartbeat, ServerResponse
from backend.app.api.routes.servers import register_server
from backend.app.services.anomaly_service import anomaly_service
from backend.app.services.baseline_service import BaselineEngine
from backend.app.services.incident_service import IncidentIntelligenceService
from backend.app.services.recommendation_service import RecommendationEngine
from backend.app.services.server_service import ServerService
from backend.app.services.telemetry_buffer import telemetry_buffer

router = APIRouter(prefix="/agent", tags=["InfraMind Host Telemetry Agent"])


class AgentHeartbeatPayload(BaseModel):
    server_id: str
    agent_id: str
    agent_version: str = "1.0.0"
    timestamp: Optional[str] = None
    cpu_utilization: Optional[float] = None
    memory_utilization: Optional[float] = None
    disk_utilization: Optional[float] = None


class AgentMetricsPayload(BaseModel):
    server_id: str
    agent_id: str
    agent_version: str = "1.0.0"
    timestamp: str
    telemetry: Dict[str, Any]


async def verify_agent_auth(
    x_agent_secret: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db),
) -> Optional[str]:
    """
    Validate agent credential against organization-scoped AgentApiKey records
    or configured AGENT_SECRET. Returns organization_id if matched via API key.
    """
    if not x_agent_secret:
        if settings.is_production:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Agent Authentication Token Required",
            )
        return None

    # 1. Check per-organization AgentApiKey
    digest = hash_api_key(x_agent_secret)
    api_key = (
        await db.execute(
            select(AgentApiKey).where(
                AgentApiKey.key_hash == digest,
                AgentApiKey.is_active.is_(True),
            )
        )
    ).scalar_one_or_none()
    if api_key:
        api_key.last_used_at = datetime.now(timezone.utc)
        await db.flush()
        return api_key.organization_id

    # 2. Check configured shared secret (never use hardcoded fallback in production)
    expected_secret = settings.AGENT_SECRET
    if expected_secret and hmac.compare_digest(x_agent_secret, expected_secret):
        return None

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid Agent Authentication Token",
    )


@router.post("/register", response_model=ServerResponse)
async def register_agent_node(
    payload: ServerCreate,
    org_id: Optional[str] = Depends(verify_agent_auth),
    db: AsyncSession = Depends(get_db),
) -> ServerResponse:
    if settings.is_production and not org_id:
        raise HTTPException(status_code=403, detail="Organization agent key required")
    existing = await ServerService.get_server_by_hostname(db, payload.hostname)
    if existing:
        if existing.organization_id != org_id:
            raise HTTPException(status_code=409, detail="Hostname unavailable; choose a unique hostname")
        return ServerResponse.model_validate(existing)
    return await register_server(payload=payload, ctx={"org_id": org_id} if org_id else None, db=db)


async def resolve_agent_server(db: AsyncSession, server_id: str, org_id: Optional[str]):
    server = await ServerService.get_server_by_id(db, server_id)
    if not server:
        server = await ServerService.get_server_by_hostname(db, server_id)
    if server and server.organization_id != org_id and (org_id or settings.is_production):
        raise HTTPException(status_code=404, detail="Server not found in workspace")
    if settings.is_production and (not org_id or not server):
        raise HTTPException(status_code=404, detail="Register a server with your organization agent key first")
    return server


@router.post("/heartbeat", response_model=Dict[str, Any])
async def agent_heartbeat(
    payload: AgentHeartbeatPayload,
    org_id: Optional[str] = Depends(verify_agent_auth),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """
    Heartbeat endpoint for monitored infrastructure agents.
    Updates Server DB last_heartbeat and health state machine when registered.
    """
    now = datetime.now(timezone.utc)
    server = await resolve_agent_server(db, payload.server_id, org_id)
    if server:
        if org_id and server.organization_id and server.organization_id != org_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Tenant mismatch for server")
        await ServerService.process_heartbeat(
            db,
            server.id,
            ServerHeartbeat(
                cpu_utilization=payload.cpu_utilization,
                memory_utilization=payload.memory_utilization,
                disk_utilization=payload.disk_utilization,
                agent_version=payload.agent_version,
            ),
        )

    return {
        "status": "ACK",
        "server_id": payload.server_id,
        "agent_id": payload.agent_id,
        "organization_id": org_id,
        "heartbeat_received_at": now.isoformat(),
        "next_heartbeat_expected_in_seconds": settings.COLLECTOR_INTERVAL_SECONDS,
    }


@router.post("/metrics", response_model=Dict[str, Any])
async def ingest_agent_metrics(
    payload: AgentMetricsPayload,
    org_id: Optional[str] = Depends(verify_agent_auth),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """
    Direct authenticated telemetry ingestion endpoint for external InfraMind agents.
    Ingests genuine time-series telemetry into the ring buffer and persistent storage.
    """
    server = await resolve_agent_server(db, payload.server_id, org_id)
    if server:
        payload.server_id = server.id
        payload.telemetry["hostname"] = server.hostname
    telemetry_buffer.record_sample(payload.server_id, payload.telemetry, update_primary=False)
    await telemetry_buffer._broadcast_to_subscribers({
        **payload.telemetry,
        "hostname": payload.telemetry.get("hostname", payload.server_id),
        "server_id": payload.server_id,
        "organization_id": org_id,
    })

    cpu = float(payload.telemetry.get("cpu", {}).get("utilization_percent", 0.0))
    mem = float(payload.telemetry.get("memory", {}).get("utilization_percent", 0.0))
    disk = float(payload.telemetry.get("disk", {}).get("utilization_percent", 0.0))
    load_1m = float(payload.telemetry.get("system", {}).get("load_1m", 0.0))
    rx_bps = float(payload.telemetry.get("network", {}).get("rx_bytes_per_sec", 0.0))
    tx_bps = float(payload.telemetry.get("network", {}).get("tx_bytes_per_sec", 0.0))

    db.add(
        TelemetrySample(
            organization_id=org_id,
            server_id=payload.server_id,
            hostname=payload.telemetry.get("hostname", payload.server_id),
            cpu_percent=cpu,
            memory_percent=mem,
            disk_percent=disk,
            load_1m=load_1m,
            net_rx_bps=rx_bps,
            net_tx_bps=tx_bps,
            data_source="ACTUAL",
        )
    )

    if org_id:
        db.add(UsageMetric(organization_id=org_id, metric_name="telemetry_samples_ingested", quantity=1.0))

    # Real-time autonomous detection pipeline: Baseline -> Anomaly -> Incident -> Recommendation
    resolved_server_id = server.id if server else None

    cpu_history = telemetry_buffer.get_metric_history(payload.server_id, "cpu_utilization", max_samples=60) or [cpu]
    baseline = BaselineEngine.compute_statistical_profile(cpu_history)
    is_anomaly, anomaly_score, severity, explanation = anomaly_service.evaluate_metric(
        server_id=payload.server_id,
        metric_name="cpu_utilization",
        current_value=cpu,
        baseline_profile=baseline,
    )

    incident_created_id = None
    recommendations_created = 0
    suppressed_by_maintenance = False
    if resolved_server_id and (is_anomaly or cpu >= 85.0 or mem >= 90.0 or disk >= 90.0):
        now_utc = datetime.now(timezone.utc)
        mw_rows = (
            await db.execute(
                select(MaintenanceWindow).where(
                    MaintenanceWindow.starts_at <= now_utc,
                    MaintenanceWindow.ends_at >= now_utc,
                    MaintenanceWindow.organization_id == org_id,
                )
            )
        ).scalars().all()
        if any(mw.target_hostname in (None, "", server.hostname) for mw in mw_rows):
            suppressed_by_maintenance = True
        else:
            if is_anomaly:
                await anomaly_service.record_anomaly_event(
                    db,
                    server_id=resolved_server_id,
                    metric_name="cpu_utilization",
                    observed_value=cpu,
                    expected_value=baseline.get("median", cpu),
                    anomaly_score=anomaly_score,
                    severity=severity,
                    explanation=explanation,
                )
            inc_sev = IncidentSeverity.P1_CRITICAL if (cpu >= 90.0 or mem >= 95.0) else IncidentSeverity.P2_HIGH
            inc, _ = await IncidentIntelligenceService.create_or_deduplicate_incident(
                db,
                server_id=resolved_server_id,
                title=f"Resource Saturation on {server.hostname}",
                summary=f"CPU {cpu}%, Memory {mem}%, Disk {disk}% ({explanation})",
                dedup_key=f"{resolved_server_id}:resource-saturation",
                severity=inc_sev,
                organization_id=org_id,
            )
            incident_created_id = inc.id
            top_proc = (payload.telemetry.get("top_processes") or [None])[0]
            recs = await RecommendationEngine.generate_recommendations(
                db,
                server_id=resolved_server_id,
                cpu_utilization=cpu,
                memory_utilization=mem,
                disk_utilization=disk,
                top_process=top_proc,
            )
            recommendations_created = len(recs)

    await db.flush()
    return {
        "status": "INGESTED",
        "server_id": payload.server_id,
        "organization_id": org_id,
        "metrics_count": len(payload.telemetry),
        "anomaly_detected": is_anomaly,
        "suppressed_by_maintenance": suppressed_by_maintenance,
        "incident_id": incident_created_id,
        "recommendations_generated": recommendations_created,
        "ingested_at": datetime.now(timezone.utc).isoformat(),
    }
