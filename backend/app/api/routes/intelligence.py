import asyncio
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from backend.app.core.database import get_db
from backend.app.core.config import settings
from backend.app.core.security import get_optional_auth_context
from backend.app.models.server import Server
from backend.app.monitoring.host_collector import host_collector
from backend.app.services.anomaly_service import anomaly_service
from backend.app.services.baseline_service import BaselineEngine
from backend.app.services.forecast_service import ForecastingEngine
from backend.app.services.risk_service import RiskAssessmentEngine
from backend.app.services.server_service import ServerService
from backend.app.services.telemetry_buffer import telemetry_buffer

router = APIRouter(prefix="/intelligence", tags=["Intelligence, Baselines & Risk"])


@router.get("/overview", response_model=Dict[str, Any])
async def get_intelligence_overview(
    server_id: Optional[str] = None,
    ctx: Optional[Dict[str, Any]] = Depends(get_optional_auth_context),
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """
    Unified intelligence snapshot: Live telemetry, dynamic baseline on real measured history,
    Isolation Forest anomaly scoring, multi-horizon forecasts, and composite risk index.
    Zero synthetic fallbacks.
    """
    # 1. Fetch live telemetry snapshot scoped to organization when authenticated
    if ctx:
        org_servers = list(
            (await db.execute(select(Server).where(Server.organization_id == ctx["org_id"]))).scalars().all()
        )
        target = next((s for s in org_servers if s.id == server_id or s.hostname == server_id), None) if server_id else (org_servers[0] if org_servers else None)
        live = telemetry_buffer._latest_by_host.get(target.id) if target else None
        if not live:
            now_iso = datetime.now(timezone.utc).isoformat()
            return {
                "timestamp": now_iso,
                "hostname": target.hostname if target else None,
                "telemetry_freshness": {"is_stale": True, "status": "NO_TELEMETRY", "last_seen_at": None},
                "telemetry": None,
                "baseline": None,
                "anomaly": None,
                "forecast": None,
                "risk_assessment": None,
                "recent_time_series": {"cpu": [], "memory": []},
            }
        hostname = target.id
    else:
        live = telemetry_buffer.latest_telemetry or await asyncio.to_thread(host_collector.collect_live_telemetry, True)
        hostname = live.get("hostname") or host_collector.hostname
        telemetry_buffer.record_sample(hostname, live)

    cpu = live["cpu"]["utilization_percent"]
    mem = live["memory"]["utilization_percent"]
    disk = live["disk"]["utilization_percent"]
    now = datetime.now(timezone.utc)

    # 2. Extract real historical samples from ring buffer
    cpu_history = telemetry_buffer.get_metric_history(hostname, "cpu_utilization", max_samples=60)
    if not cpu_history:
        cpu_history = [cpu]

    # 3. Compute dynamic statistical baseline strictly from real observed telemetry
    baseline_profile = BaselineEngine.compute_statistical_profile(cpu_history)

    # 4. Evaluate Anomaly using Isolation Forest on real telemetry distribution
    is_anomaly, anomaly_score, severity, explanation = anomaly_service.evaluate_metric(
        server_id=server_id or hostname,
        metric_name="cpu_utilization",
        current_value=cpu,
        baseline_profile=baseline_profile
    )

    # 5. Multi-Horizon Forecast strictly from real observed telemetry sequence
    forecast_horizons = ForecastingEngine.forecast_horizons(cpu_history)

    # 6. Check Telemetry Freshness
    is_stale, last_seen_iso = telemetry_buffer.is_stale(hostname, timeout_seconds=30)

    # 7. Calculate Composite Risk Score
    risk = RiskAssessmentEngine.calculate_risk_score(
        cpu_utilization=cpu,
        memory_utilization=mem,
        disk_utilization=disk,
        anomaly_score=anomaly_score if is_anomaly else 0.05,
        forecast_30m_cpu=forecast_horizons[30]["predicted_value"],
        is_server_offline=is_stale
    )

    return {
        "timestamp": now.isoformat(),
        "hostname": hostname,
        "telemetry_freshness": {
            "is_stale": is_stale,
            "status": "TELEMETRY_DISCONNECTED" if is_stale else "LIVE_STREAMING",
            "last_seen_at": last_seen_iso or now.isoformat(),
        },
        "telemetry": live,
        "baseline": baseline_profile,
        "anomaly": {
            "is_anomaly": is_anomaly,
            "anomaly_score": anomaly_score,
            "severity": severity.value,
            "explanation": explanation,
        },
        "forecast": forecast_horizons,
        "risk_assessment": risk,
        "recent_time_series": {
            "cpu": telemetry_buffer.get_time_series_points(hostname, "cpu_utilization", max_samples=30),
            "memory": telemetry_buffer.get_time_series_points(hostname, "memory_utilization", max_samples=30),
        }
    }


@router.get("/predictive", response_model=Dict[str, Any])
async def get_predictive_risk_center(
    hostname: Optional[str] = Query(None, description="Target hostname (defaults to primary host)"),
    ctx: Optional[Dict[str, Any]] = Depends(get_optional_auth_context),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """
    Unified Predictive Risk Center:
    Disk time-to-exhaustion, memory growth detection, and walk-forward forecast backtesting.
    """
    if ctx:
        servers = list((await db.execute(select(Server).where(Server.organization_id == ctx["org_id"]))).scalars().all())
        target = next((s for s in servers if s.id == hostname or s.hostname == hostname), None) if hostname else (servers[0] if servers else None)
        if hostname and not target:
            raise HTTPException(status_code=404, detail="Server not found in workspace")
        if not target or target.id not in telemetry_buffer._latest_by_host or telemetry_buffer.is_stale(target.id, timeout_seconds=settings.SERVER_HEARTBEAT_TIMEOUT_SECONDS)[0]:
            return {"hostname": target.hostname if target else None, "status": "NO_TELEMETRY",
                    "cpu_forecast": {}, "cpu_backtest": ForecastingEngine.backtest_forecast([]),
                    "memory_growth": ForecastingEngine.detect_memory_growth([]),
                    "disk_exhaustion": ForecastingEngine.estimate_disk_time_to_exhaustion([]),
                    "timestamp": datetime.now(timezone.utc).isoformat()}
        target_host = target.id
    else:
        live = telemetry_buffer.latest_telemetry or await asyncio.to_thread(host_collector.collect_live_telemetry, False)
        target_host = hostname or live.get("hostname") or host_collector.hostname

    cpu_history = telemetry_buffer.get_metric_history(target_host, "cpu_utilization", max_samples=120)
    mem_history = telemetry_buffer.get_metric_history(target_host, "memory_utilization", max_samples=120)
    disk_history = telemetry_buffer.get_metric_history(target_host, "disk_utilization", max_samples=120)

    return {
        "hostname": target_host,
        "cpu_forecast": ForecastingEngine.forecast_horizons(cpu_history),
        "cpu_backtest": ForecastingEngine.backtest_forecast(cpu_history),
        "memory_growth": ForecastingEngine.detect_memory_growth(mem_history),
        "disk_exhaustion": ForecastingEngine.estimate_disk_time_to_exhaustion(disk_history),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
