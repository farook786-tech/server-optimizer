from datetime import datetime, timezone
from enum import Enum
from typing import Optional
from sqlalchemy import DateTime, Integer, String, Text, JSON
from sqlalchemy.orm import Mapped, mapped_column, relationship
from backend.app.models.base import Base


class ServerStatus(str, Enum):
    PENDING = "PENDING"
    HEALTHY = "HEALTHY"
    DEGRADED = "DEGRADED"
    CRITICAL = "CRITICAL"
    OFFLINE = "OFFLINE"


class ServerEnvironment(str, Enum):
    PRODUCTION = "production"
    STAGING = "staging"
    DEVELOPMENT = "development"


class Server(Base):
    """
    Monitored Server Node entity.
    Stores infrastructure metadata, state machine transitions, and telemetry heartbeat stamps.
    """
    __tablename__ = "servers"

    organization_id: Mapped[Optional[str]] = mapped_column(String(36), index=True, nullable=True)
    hostname: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    ip_address: Mapped[str] = mapped_column(String(45), nullable=False)
    os: Mapped[str] = mapped_column(String(64), nullable=False)
    environment: Mapped[str] = mapped_column(String(32), default=ServerEnvironment.DEVELOPMENT.value, nullable=False)
    agent_version: Mapped[str] = mapped_column(String(32), default="1.0.0", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default=ServerStatus.PENDING.value, index=True, nullable=False)
    
    # Hardware specs (reported by agent)
    cpu_cores: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    total_memory_mb: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    total_disk_gb: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    
    # Telemetry and state tracking
    last_heartbeat: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    health_reason: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    tags: Mapped[Optional[dict]] = mapped_column(JSON, default=dict, nullable=True)

    def is_heartbeat_expired(self, timeout_seconds: int = 30) -> bool:
        """Determines if the server heartbeat has timed out."""
        if not self.last_heartbeat:
            return True
        now = datetime.now(timezone.utc)
        hb = self.last_heartbeat if self.last_heartbeat.tzinfo else self.last_heartbeat.replace(tzinfo=timezone.utc)
        return (now - hb).total_seconds() > timeout_seconds
