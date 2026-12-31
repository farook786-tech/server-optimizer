from datetime import datetime, timezone
from typing import List, Optional
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from backend.app.core.config import settings
from backend.app.core.logging import logger
from backend.app.models.audit import AuditLog
from backend.app.models.server import Server, ServerStatus
from backend.app.schemas.server import ServerCreate, ServerHeartbeat, ServerUpdate


class ServerService:
    """
    Service managing server registration, health state transitions, and heartbeats.
    """
    @staticmethod
    async def create_server(
        db: AsyncSession,
        payload: ServerCreate,
        organization_id: Optional[str] = None,
    ) -> Server:
        """Register a new monitored server node."""
        server = Server(
            organization_id=organization_id,
            hostname=payload.hostname,
            ip_address=payload.ip_address,
            os=payload.os,
            environment=payload.environment.value,
            agent_version=payload.agent_version,
            cpu_cores=payload.cpu_cores,
            total_memory_mb=payload.total_memory_mb,
            total_disk_gb=payload.total_disk_gb,
            tags=payload.tags,
            status=ServerStatus.PENDING.value,
            health_reason="Server registered. Awaiting initial telemetry heartbeat.",
        )
        db.add(server)
        
        # Add audit log
        audit = AuditLog(
            actor="system",
            action="SERVER_REGISTERED",
            resource_type="server",
            resource_id=server.id,
            details={"hostname": server.hostname, "ip": server.ip_address}
        )
        db.add(audit)
        await db.flush()
        await db.refresh(server)
        logger.info(f"Registered new server node: {server.hostname} ({server.id})")
        return server

    @staticmethod
    async def get_server_by_id(db: AsyncSession, server_id: str) -> Optional[Server]:
        """Fetch server by UUID."""
        stmt = select(Server).where(Server.id == server_id)
        result = await db.execute(stmt)
        return result.scalar_one_or_none()

    @staticmethod
    async def get_server_by_hostname(db: AsyncSession, hostname: str) -> Optional[Server]:
        """Fetch server by unique hostname."""
        stmt = select(Server).where(Server.hostname == hostname)
        result = await db.execute(stmt)
        return result.scalar_one_or_none()

    @staticmethod
    async def list_servers(
        db: AsyncSession,
        environment: Optional[str] = None,
        organization_id: Optional[str] = None,
    ) -> List[Server]:
        """List all registered servers with evaluated heartbeat statuses."""
        stmt = select(Server)
        if organization_id is not None:
            stmt = stmt.where(Server.organization_id == organization_id)
        if environment:
            stmt = stmt.where(Server.environment == environment)
        result = await db.execute(stmt)
        servers = list(result.scalars().all())

        # Evaluate real-time offline status if heartbeat timed out
        for server in servers:
            if server.status != ServerStatus.PENDING.value and server.is_heartbeat_expired(settings.SERVER_HEARTBEAT_TIMEOUT_SECONDS):
                if server.status != ServerStatus.OFFLINE.value:
                    server.status = ServerStatus.OFFLINE.value
                    server.health_reason = f"Heartbeat missed for > {settings.SERVER_HEARTBEAT_TIMEOUT_SECONDS}s"

        return servers

    @staticmethod
    async def update_server(db: AsyncSession, server_id: str, payload: ServerUpdate) -> Optional[Server]:
        """Update server attributes."""
        server = await ServerService.get_server_by_id(db, server_id)
        if not server:
            return None

        update_data = payload.model_dump(exclude_unset=True)
        if "environment" in update_data and update_data["environment"]:
            update_data["environment"] = update_data["environment"].value
        if "status" in update_data and update_data["status"]:
            update_data["status"] = update_data["status"].value

        for key, value in update_data.items():
            setattr(server, key, value)

        await db.flush()
        await db.refresh(server)
        return server

    @staticmethod
    async def process_heartbeat(
        db: AsyncSession,
        server_id: str,
        heartbeat: ServerHeartbeat
    ) -> Optional[Server]:
        """
        Record heartbeat and calculate deterministic health state transition.
        """
        server = await ServerService.get_server_by_id(db, server_id)
        if not server:
            return None

        server.last_heartbeat = datetime.now(timezone.utc)
        if heartbeat.agent_version:
            server.agent_version = heartbeat.agent_version

        # Health state transition logic based on real telemetry
        cpu = heartbeat.cpu_utilization or 0.0
        mem = heartbeat.memory_utilization or 0.0
        disk = heartbeat.disk_utilization or 0.0

        if cpu >= 95.0 or mem >= 95.0 or disk >= 95.0:
            server.status = ServerStatus.CRITICAL.value
            server.health_reason = f"Critical saturation: CPU {cpu}%, Mem {mem}%, Disk {disk}%"
        elif cpu >= 85.0 or mem >= 85.0 or disk >= 85.0:
            server.status = ServerStatus.DEGRADED.value
            server.health_reason = f"High load pressure: CPU {cpu}%, Mem {mem}%, Disk {disk}%"
        else:
            server.status = ServerStatus.HEALTHY.value
            server.health_reason = "Nominal operating telemetry within thresholds"

        await db.flush()
        await db.refresh(server)
        return server
