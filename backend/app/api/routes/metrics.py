import asyncio
import json
from datetime import datetime, timezone
from typing import Any, Dict, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from backend.app.core.config import settings
from backend.app.core.database import get_db
from backend.app.core.security import (
    create_sse_ticket,
    decode_access_token,
    get_optional_auth_context,
    require_auth_context,
    verify_sse_ticket,
)
from backend.app.models.server import Server
from backend.app.monitoring.host_collector import host_collector
from backend.app.monitoring.prometheus_client import prometheus_client
from backend.app.services.telemetry_buffer import telemetry_buffer

router = APIRouter(prefix="/metrics", tags=["Metrics & Telemetry"])


@router.get("/live", response_model=Dict[str, Any])
async def get_live_metrics(
    include_processes: bool = Query(True, description="Include top CPU-consuming processes"),
    max_processes: int = Query(10, ge=1, le=50, description="Max processes to return"),
    server_id: Optional[str] = Query(None, description="Optional target server ID"),
    ctx: Optional[Dict[str, Any]] = Depends(get_optional_auth_context),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """
    Returns real, instantaneous OS telemetry metrics.
    When authenticated, strictly scoped to the caller's organization servers.
    """
    if ctx:
        org_servers = list(
            (await db.execute(select(Server).where(Server.organization_id == ctx["org_id"]))).scalars().all()
        )
        target = next((s for s in org_servers if s.id == server_id or s.hostname == server_id), None) if server_id else (org_servers[0] if org_servers else None)
        if not target:
            return {"status": "NO_TELEMETRY", "organization_id": ctx["org_id"], "hostname": None}
        latest = telemetry_buffer._latest_by_host.get(target.id) or telemetry_buffer._latest_by_host.get(target.hostname)
        if not latest:
            return {"status": "NO_TELEMETRY", "organization_id": ctx["org_id"], "server_id": target.id, "hostname": target.hostname}
        return latest

    if telemetry_buffer.latest_telemetry:
        return telemetry_buffer.latest_telemetry
    telemetry = await asyncio.to_thread(
        host_collector.collect_live_telemetry,
        include_processes,
        max_processes,
    )
    telemetry_buffer.record_sample(telemetry["hostname"], telemetry)
    return telemetry


@router.post("/stream-ticket", response_model=Dict[str, Any])
async def issue_sse_stream_ticket(
    ctx: Dict[str, Any] = Depends(require_auth_context),
) -> Dict[str, Any]:
    """Issue a short-lived (60s) SSE stream ticket so long-lived JWTs are never placed in URLs."""
    return {
        "ticket": create_sse_ticket(ctx["sub"], ctx["org_id"], ttl_seconds=60),
        "expires_in_seconds": 60,
    }


@router.get("/stream")
async def stream_live_telemetry(
    ticket: Optional[str] = Query(None, description="Short-lived (60s) SSE ticket"),
    token: Optional[str] = Query(None, description="Deprecated query JWT (disabled in production)"),
) -> StreamingResponse:
    """
    Server-Sent Events (SSE) stream broadcasting real-time host telemetry.
    In production, a valid short-lived SSE ticket is mandatory.
    """
    org_id: Optional[str] = None
    if ticket:
        org_id = verify_sse_ticket(ticket)["org_id"]
    elif token:
        if settings.is_production:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Long-lived JWT query tokens are forbidden in production; use /api/metrics/stream-ticket.",
            )
        org_id = decode_access_token(token)["org_id"]
    elif settings.is_production:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="SSE stream ticket required in production mode.",
        )

    queue = await telemetry_buffer.register_stream_subscriber()

    async def event_generator():
        try:
            # Emit immediate snapshot on connect for zero-latency UI startup
            if not org_id:
                initial = telemetry_buffer.latest_telemetry
                if not initial:
                    initial = await asyncio.to_thread(host_collector.collect_live_telemetry, True)
                    telemetry_buffer.record_sample(initial["hostname"], initial)
                yield f"data: {json.dumps(telemetry_buffer._build_stream_payload(initial))}\n\n"

            while True:
                try:
                    sample = await asyncio.wait_for(queue.get(), timeout=15.0)
                    if org_id and sample.get("organization_id") != org_id:
                        continue
                    yield f"data: {json.dumps(sample)}\n\n"
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
        except asyncio.CancelledError:
            pass
        finally:
            telemetry_buffer.unregister_stream_subscriber(queue)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        }
    )


@router.get("/host", response_model=Dict[str, Any])
async def get_host_metadata() -> Dict[str, Any]:
    """
    Returns host hardware and operating system specifications.
    """
    return host_collector.get_host_metadata()


@router.get("/raw")
async def get_raw_prometheus_metrics() -> Response:
    """
    Prometheus Scrape Target endpoint.
    Exposes real host telemetry formatted in standard Prometheus exposition text format.
    """
    telemetry = telemetry_buffer.latest_telemetry or await asyncio.to_thread(
        host_collector.collect_live_telemetry, False
    )
    hostname = telemetry["hostname"]

    lines = [
        "# HELP node_cpu_utilization_percent Real-time CPU utilization percentage",
        "# TYPE node_cpu_utilization_percent gauge",
        f'node_cpu_utilization_percent{{hostname="{hostname}"}} {telemetry["cpu"]["utilization_percent"]}',
        "",
        "# HELP node_memory_utilization_percent Real-time Memory utilization percentage",
        "# TYPE node_memory_utilization_percent gauge",
        f'node_memory_utilization_percent{{hostname="{hostname}"}} {telemetry["memory"]["utilization_percent"]}',
        "",
        "# HELP node_memory_total_bytes Total system memory in bytes",
        "# TYPE node_memory_total_bytes gauge",
        f'node_memory_total_bytes{{hostname="{hostname}"}} {int(telemetry["memory"]["total_mb"] * 1024 * 1024)}',
        "",
        "# HELP node_memory_available_bytes Available system memory in bytes",
        "# TYPE node_memory_available_bytes gauge",
        f'node_memory_available_bytes{{hostname="{hostname}"}} {int(telemetry["memory"]["available_mb"] * 1024 * 1024)}',
        "",
        "# HELP node_disk_utilization_percent Disk storage utilization percentage",
        "# TYPE node_disk_utilization_percent gauge",
        f'node_disk_utilization_percent{{hostname="{hostname}"}} {telemetry["disk"]["utilization_percent"]}',
        "",
        "# HELP node_network_rx_bytes_per_sec Inbound network bandwidth rate in bytes/sec",
        "# TYPE node_network_rx_bytes_per_sec gauge",
        f'node_network_rx_bytes_per_sec{{hostname="{hostname}"}} {telemetry["network"]["rx_bytes_per_sec"]}',
        "",
        "# HELP node_network_tx_bytes_per_sec Outbound network bandwidth rate in bytes/sec",
        "# TYPE node_network_tx_bytes_per_sec gauge",
        f'node_network_tx_bytes_per_sec{{hostname="{hostname}"}} {telemetry["network"]["tx_bytes_per_sec"]}',
        "",
        "# HELP node_load_1m 1-minute system load average",
        "# TYPE node_load_1m gauge",
        f'node_load_1m{{hostname="{hostname}"}} {telemetry["system"]["load_1m"]}',
    ]

    return Response(
        content="\n".join(lines) + "\n",
        media_type="text/plain; version=0.0.4; charset=utf-8"
    )


@router.get("/query", response_model=Dict[str, Any])
async def query_promql(
    query: str = Query(..., description="PromQL query expression")
) -> Dict[str, Any]:
    """
    Execute instant PromQL query against Prometheus TSDB.
    """
    try:
        return await prometheus_client.query(query)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Prometheus query failed: {str(exc)}")


@router.get("/query_range", response_model=Dict[str, Any])
async def query_promql_range(
    query: str = Query(..., description="PromQL query expression"),
    start_seconds_ago: int = Query(3600, ge=60, le=86400, description="Start time in seconds before now"),
    step: str = Query("15s", description="Query resolution step (e.g. 15s, 1m)")
) -> Dict[str, Any]:
    """
    Execute range PromQL query against Prometheus TSDB.
    """
    now = datetime.now(timezone.utc)
    start = datetime.fromtimestamp(now.timestamp() - start_seconds_ago, tz=timezone.utc)
    try:
        return await prometheus_client.query_range(query, start, now, step)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Prometheus range query failed: {str(exc)}")


@router.get("/targets", response_model=list[Dict[str, Any]])
async def get_prometheus_http_sd_targets(
    db: AsyncSession = Depends(get_db),
) -> list[Dict[str, Any]]:
    """
    Dynamic Prometheus HTTP Service Discovery (http_sd_configs) target list.
    Exposes registered servers so Prometheus can dynamically scrape monitored hosts.
    """
    servers = (await db.execute(select(Server))).scalars().all()
    targets = [
        {
            "targets": [f"{s.ip_address}:9100"],
            "labels": {
                "hostname": s.hostname,
                "environment": s.environment,
                "os": s.os,
                "server_id": s.id,
            },
        }
        for s in servers
    ]
    if not targets:
        targets.append({
            "targets": ["localhost:8000"],
            "labels": {"hostname": host_collector.hostname, "job": "inframind-self"},
        })
    return targets
