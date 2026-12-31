import asyncio
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from backend.app.core.database import get_db
from backend.app.core.security import get_optional_auth_context
from backend.app.monitoring.host_collector import host_collector
from backend.app.schemas.server import (
    ServerCreate,
    ServerHeartbeat,
    ServerResponse,
    ServerUpdate,
)
from backend.app.services.server_service import ServerService
from backend.app.services.telemetry_buffer import telemetry_buffer

router = APIRouter(prefix="/servers", tags=["Server Management"])


from datetime import datetime, timezone
from backend.app.models.server import Server
from backend.app.models.tenant import Organization
from sqlalchemy import func, select


@router.post("", response_model=ServerResponse, status_code=status.HTTP_201_CREATED)
async def register_server(
    payload: ServerCreate,
    ctx: Optional[Dict[str, Any]] = Depends(get_optional_auth_context),
    db: AsyncSession = Depends(get_db),
) -> ServerResponse:
    """Register a new monitored server node, enforcing trial expiration and org server limits."""
    existing = await ServerService.get_server_by_hostname(db, payload.hostname)
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Server with hostname '{payload.hostname}' is already registered."
        )
    if ctx:
        org = (await db.execute(select(Organization).where(Organization.id == ctx["org_id"]))).scalar_one_or_none()
        if org:
            if org.subscription_status == "trialing" and org.trial_ends_at:
                t_end = org.trial_ends_at if org.trial_ends_at.tzinfo else org.trial_ends_at.replace(tzinfo=timezone.utc)
                if datetime.now(timezone.utc) > t_end:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Free trial has expired. Upgrade workspace plan to register new servers.",
                    )
            current_count = (
                await db.execute(select(func.count(Server.id)).where(Server.organization_id == org.id))
            ).scalar() or 0
            if current_count >= org.max_servers:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Server limit reached ({org.max_servers} max for '{org.plan_tier}' plan).",
                )
    server = await ServerService.create_server(db, payload, organization_id=ctx["org_id"] if ctx else None)
    return ServerResponse.model_validate(server)


@router.get("", response_model=List[ServerResponse])
async def list_servers(
    environment: Optional[str] = Query(None, description="Filter by environment"),
    ctx: Optional[Dict[str, Any]] = Depends(get_optional_auth_context),
    db: AsyncSession = Depends(get_db),
) -> List[ServerResponse]:
    """List all registered servers and evaluate real-time heartbeat states."""
    servers = await ServerService.list_servers(
        db,
        environment=environment,
        organization_id=ctx["org_id"] if ctx else None,
    )
    return [ServerResponse.model_validate(s) for s in servers]


@router.get("/self", response_model=ServerResponse)
async def get_or_register_self(
    db: AsyncSession = Depends(get_db)
) -> ServerResponse:
    """
    Get or automatically register the local host machine telemetry node.
    """
    meta = host_collector.get_host_metadata()
    server = await ServerService.get_server_by_hostname(db, meta["hostname"])
    if not server:
        create_payload = ServerCreate(
            hostname=meta["hostname"],
            ip_address=meta["ip_address"],
            os=meta["os"],
            agent_version="1.0.0",
            cpu_cores=meta["cpu_logical_cores"],
            total_memory_mb=int(meta["total_memory_mb"]),
            total_disk_gb=int(meta["total_disk_gb"]),
            tags={"architecture": meta["architecture"], "role": "primary-host"}
        )
        server = await ServerService.create_server(db, create_payload)

    # Process immediate heartbeat with cached or offloaded live metrics
    live_telemetry = telemetry_buffer.latest_telemetry or await asyncio.to_thread(
        host_collector.collect_live_telemetry, False
    )
    server = await ServerService.process_heartbeat(
        db,
        server.id,
        ServerHeartbeat(
            cpu_utilization=live_telemetry["cpu"]["utilization_percent"],
            memory_utilization=live_telemetry["memory"]["utilization_percent"],
            disk_utilization=live_telemetry["disk"]["utilization_percent"],
            agent_version="1.0.0"
        )
    )
    return ServerResponse.model_validate(server)


@router.get("/{server_id}", response_model=ServerResponse)
async def get_server(
    server_id: str,
    ctx: Optional[Dict[str, Any]] = Depends(get_optional_auth_context),
    db: AsyncSession = Depends(get_db),
) -> ServerResponse:
    """Fetch server metadata by ID."""
    server = await ServerService.get_server_by_id(db, server_id)
    if not server or (ctx and server.organization_id != ctx["org_id"]):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Server with ID '{server_id}' not found."
        )
    return ServerResponse.model_validate(server)


@router.patch("/{server_id}", response_model=ServerResponse)
async def update_server(
    server_id: str,
    payload: ServerUpdate,
    ctx: Optional[Dict[str, Any]] = Depends(get_optional_auth_context),
    db: AsyncSession = Depends(get_db),
) -> ServerResponse:
    """Update server configuration."""
    existing = await ServerService.get_server_by_id(db, server_id)
    if not existing or (ctx and existing.organization_id != ctx["org_id"]):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Server with ID '{server_id}' not found."
        )
    server = await ServerService.update_server(db, server_id, payload)
    return ServerResponse.model_validate(server)


@router.post("/{server_id}/heartbeat", response_model=ServerResponse)
async def post_heartbeat(
    server_id: str,
    heartbeat: ServerHeartbeat,
    db: AsyncSession = Depends(get_db)
) -> ServerResponse:
    """Record telemetry heartbeat and trigger state machine evaluation."""
    server = await ServerService.process_heartbeat(db, server_id, heartbeat)
    if not server:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Server with ID '{server_id}' not found."
        )
    return ServerResponse.model_validate(server)
