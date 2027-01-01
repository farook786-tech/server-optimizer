from typing import Any, Dict, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from backend.app.core.database import get_db
from backend.app.core.security import get_optional_auth_context
from backend.app.models.server import Server
from backend.app.monitoring.host_collector import host_collector
from backend.app.services.digital_twin_service import DigitalTwinService
from backend.app.services.server_service import ServerService

router = APIRouter(prefix="/digital-twin", tags=["Digital Twin & Knowledge Graph"])


@router.get("/topology", response_model=Dict[str, Any])
async def get_topology(
    ctx: Optional[Dict[str, Any]] = Depends(get_optional_auth_context),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """
    Fetch Digital Twin topology graph scoped to the caller's organization when authenticated.
    """
    if ctx:
        org_server_ids = list(
            (await db.execute(select(Server.id).where(Server.organization_id == ctx["org_id"]))).scalars().all()
        )
        return await DigitalTwinService.get_topology_graph(db, allowed_server_ids=org_server_ids)

    meta = host_collector.get_host_metadata()
    host_server = await ServerService.get_server_by_hostname(db, meta["hostname"])
    if host_server:
        await DigitalTwinService.initialize_default_topology(db, host_server)

    return await DigitalTwinService.get_topology_graph(db)


@router.get("/blast-radius/{node_id}", response_model=Dict[str, Any])
async def get_blast_radius(
    node_id: str,
    ctx: Optional[Dict[str, Any]] = Depends(get_optional_auth_context),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """
    Calculate blast radius for a given failing component, enforcing tenant ownership.
    """
    allowed_server_ids = None
    if ctx:
        allowed_server_ids = list(
            (await db.execute(select(Server.id).where(Server.organization_id == ctx["org_id"]))).scalars().all()
        )
        graph = await DigitalTwinService.get_topology_graph(db, allowed_server_ids=allowed_server_ids)
        if node_id not in {n["id"] for n in graph["nodes"]}:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Topology node not found")

    return await DigitalTwinService.calculate_blast_radius(db, node_id, allowed_server_ids=allowed_server_ids)
