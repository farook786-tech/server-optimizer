import asyncio
from typing import Any, Dict, Optional
from fastapi import APIRouter, Body, Depends, HTTPException
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession
from backend.app.core.config import settings
from backend.app.core.database import get_db
from backend.app.core.security import get_optional_auth_context
from backend.app.models.anomaly import AnomalyEvent
from backend.app.models.incident import Incident
from backend.app.models.server import Server
from backend.app.monitoring.host_collector import host_collector
from backend.app.services.digital_twin_service import DigitalTwinService
from backend.app.services.forecast_service import ForecastingEngine
from backend.app.services.orion_service import OrionIntelligenceService
from backend.app.services.telemetry_buffer import telemetry_buffer

router = APIRouter(prefix="/orion", tags=["Orion Intelligence Engine"])


@router.post("/investigate", response_model=Dict[str, Any])
async def investigate_with_orion(
    query: str = Body(..., embed=True, description="Natural language infrastructure question for Orion"),
    server_id: Optional[str] = Body(None, embed=True, description="Optional target server ID"),
    ctx: Optional[Dict[str, Any]] = Depends(get_optional_auth_context),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """
    Ask Orion 2.0: Natural-language infrastructure investigation grounded in the
    authenticated organization's authorized telemetry, anomalies, incidents, and topology.
    """
    org_id = ctx["org_id"] if ctx else None
    org_servers = []
    if org_id:
        org_servers = list(
            (await db.execute(select(Server).where(Server.organization_id == org_id))).scalars().all()
        )

    target_srv = None
    if server_id and org_servers:
        target_srv = next((s for s in org_servers if s.id == server_id or s.hostname == server_id), None)
    elif org_servers:
        target_srv = org_servers[0]

    if org_id:
        if server_id and not target_srv:
            raise HTTPException(status_code=404, detail="Server not found in workspace")
        live = telemetry_buffer._latest_by_host.get(target_srv.id) if target_srv else None
        if not live or telemetry_buffer.is_stale(target_srv.id, timeout_seconds=settings.SERVER_HEARTBEAT_TIMEOUT_SECONDS)[0]:
            reason = "No monitored servers have been enrolled." if not target_srv else "No recent telemetry is available for this server."
            steps = ["Connect or restart your monitoring agent, then retry after recent telemetry arrives."]
            return {
                "engine": "Orion Intelligence", "engine_version": "2.0", "query": query,
                "target_host": target_srv.hostname if target_srv else "no-servers-enrolled",
                "grounding_status": "INSUFFICIENT_DATA", "observed_facts": [reason],
                "observed_evidence": [reason], "predictions": [], "hypotheses": [],
                "possible_root_causes": [], "affected_infrastructure": [],
                "recommended_investigations": steps, "recommended_investigation_steps": steps,
                "known_uncertainties": ["Infrastructure health cannot be inferred without recent measurements."],
                "prediction_confidence": None, "supporting_metrics": None,
                "severity_classification": "UNKNOWN", "llm_analysis": None,
                "proposed_remediation": [], "similar_historical_incidents": [],
                "disk_exhaustion_estimate": ForecastingEngine.estimate_disk_time_to_exhaustion([]),
                "memory_growth_analysis": ForecastingEngine.detect_memory_growth([]),
            }
        hostname = target_srv.hostname
        buf_key = target_srv.id
    else:
        live = telemetry_buffer.latest_telemetry or await asyncio.to_thread(host_collector.collect_live_telemetry, True)
        hostname = live.get("hostname") or host_collector.hostname
        telemetry_buffer.record_sample(hostname, live)
        buf_key = hostname

    cpu_history = telemetry_buffer.get_metric_history(buf_key, "cpu_utilization", max_samples=60)
    if not cpu_history:
        cpu_history = [float(live.get("cpu", {}).get("utilization_percent", 0.0))]

    disk_history = telemetry_buffer.get_metric_history(buf_key, "disk_utilization", max_samples=60)
    mem_history = telemetry_buffer.get_metric_history(buf_key, "memory_utilization", max_samples=60)

    forecast = ForecastingEngine.forecast_horizons(cpu_history) if not org_id or len(cpu_history) >= 5 else {}
    disk_tte = ForecastingEngine.estimate_disk_time_to_exhaustion(disk_history)
    mem_growth = ForecastingEngine.detect_memory_growth(mem_history)

    anom_stmt = select(AnomalyEvent).order_by(desc(AnomalyEvent.detected_at)).limit(10)
    inc_stmt = select(Incident).order_by(desc(Incident.started_at)).limit(10)
    if org_id:
        allowed_ids = [s.id for s in org_servers]
        anom_stmt = anom_stmt.where(AnomalyEvent.server_id.in_(allowed_ids)) if allowed_ids else anom_stmt.where(AnomalyEvent.server_id == "__none__")
        inc_stmt = inc_stmt.where(Incident.organization_id == org_id)

    anomalies = [a.to_dict() for a in (await db.execute(anom_stmt)).scalars().all()]
    active_incidents = [i.to_dict() for i in (await db.execute(inc_stmt)).scalars().all()]

    graph = await DigitalTwinService.get_topology_graph(db, allowed_server_ids=[s.id for s in org_servers] if org_id else None)
    dependencies = graph.get("nodes", [])

    result = await OrionIntelligenceService.investigate(
        query=query,
        hostname=hostname,
        live_telemetry=live,
        anomalies=anomalies,
        forecast_data=forecast,
        active_incidents=active_incidents,
        dependencies=dependencies,
    )
    result["disk_exhaustion_estimate"] = disk_tte
    result["memory_growth_analysis"] = mem_growth
    return result


@router.get("/status", response_model=Dict[str, Any])
async def get_orion_status() -> Dict[str, Any]:
    """Returns the operational status of Orion Intelligence 2.0."""
    has_openai = bool(settings.OPENAI_API_KEY)
    return {
        "engine": "Orion Intelligence 2.0",
        "status": "OPERATIONAL",
        "llm_backend": f"OpenAI ({settings.ORION_MODEL})" if has_openai else "Deterministic Grounded SRE Reasoner",
        "openai_configured": has_openai,
        "capabilities": [
            "Orion Investigation",
            "Orion Incident Analysis",
            "Orion Recommendations",
            "Grounded Root-Cause Hypotheses",
            "Predictive Degradation Warnings",
            "Historical Incident Similarity",
            "Uncertainty & Evidence Reporting",
        ],
    }
