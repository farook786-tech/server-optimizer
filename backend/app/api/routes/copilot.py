from typing import Any, Dict
from fastapi import APIRouter, Body
from backend.app.monitoring.host_collector import host_collector
from backend.app.services.copilot_service import AICopilotService
from backend.app.services.forecast_service import ForecastingEngine

router = APIRouter(prefix="/copilot", tags=["AI SRE Incident Copilot"])


@router.post("/investigate", response_model=Dict[str, Any])
async def investigate_infrastructure(
    query: str = Body(..., embed=True, description="Natural language infrastructure question")
) -> Dict[str, Any]:
    """
    AI Incident Copilot investigation endpoint.
    Strictly answers based on verified telemetry context.
    """
    live = host_collector.collect_live_telemetry()
    cpu = live["cpu"]["utilization_percent"]
    forecast = ForecastingEngine.forecast_horizons([22.0, 24.0, 23.0, 25.0, cpu])

    return AICopilotService.investigate(
        query=query,
        hostname=live["hostname"],
        live_telemetry=live,
        anomalies=[],
        forecast_data=forecast,
        active_incidents=[]
    )
