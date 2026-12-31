import asyncio
from typing import Any, Dict
from fastapi import APIRouter, Query
from backend.app.monitoring.host_collector import host_collector
from backend.app.services.simulation_service import WhatIfSimulator
from backend.app.services.telemetry_buffer import telemetry_buffer

router = APIRouter(prefix="/simulate", tags=["What-If Infrastructure Simulator"])


@router.get("", response_model=Dict[str, Any])
async def run_simulation(
    traffic_delta_percent: float = Query(50.0, description="Percentage change in traffic (e.g. +50 or -30)")
) -> Dict[str, Any]:
    """
    Run What-If resource demand simulation based on current live host telemetry.
    Explicitly labeled as SIMULATION / ESTIMATE.
    """
    live = telemetry_buffer.latest_telemetry or await asyncio.to_thread(
        host_collector.collect_live_telemetry, False
    )
    return WhatIfSimulator.simulate_traffic_scaling(
        current_cpu_percent=live["cpu"]["utilization_percent"],
        current_memory_percent=live["memory"]["utilization_percent"],
        current_load_1m=live["system"]["load_1m"],
        traffic_delta_percent=traffic_delta_percent
    )
