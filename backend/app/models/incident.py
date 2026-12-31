from datetime import datetime, timezone
from enum import Enum
from typing import Optional
from sqlalchemy import DateTime, Float, ForeignKey, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column
from backend.app.models.base import Base


class IncidentStatus(str, Enum):
    OPEN = "OPEN"
    INVESTIGATING = "INVESTIGATING"
    MITIGATED = "MITIGATED"
    RESOLVED = "RESOLVED"


class IncidentSeverity(str, Enum):
    P1_CRITICAL = "P1_CRITICAL"
    P2_HIGH = "P2_HIGH"
    P3_MEDIUM = "P3_MEDIUM"
    P4_LOW = "P4_LOW"


class Incident(Base):
    """
    Correlated Infrastructure Incident grouping alerts, anomalies, and blast radius.
    """
    __tablename__ = "incidents"

    organization_id: Mapped[Optional[str]] = mapped_column(String(36), index=True, nullable=True)
    server_id: Mapped[str] = mapped_column(String(36), ForeignKey("servers.id", ondelete="CASCADE"), index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default=IncidentStatus.OPEN.value, index=True, nullable=False)
    severity: Mapped[str] = mapped_column(String(32), default=IncidentSeverity.P3_MEDIUM.value, index=True, nullable=False)
    assigned_to: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    acknowledged_by: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    acknowledged_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    dedup_key: Mapped[Optional[str]] = mapped_column(String(128), index=True, nullable=True)
    postmortem: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    
    # Blast radius and impact
    affected_services: Mapped[Optional[dict]] = mapped_column(JSON, default=list, nullable=True)
    candidate_root_causes: Mapped[Optional[dict]] = mapped_column(JSON, default=list, nullable=True)
    
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    resolved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class IncidentEvent(Base):
    """
    Temporal timeline event attached to an incident (e.g. CPU spike -> Latency degraded -> Error spike).
    """
    __tablename__ = "incident_events"

    incident_id: Mapped[str] = mapped_column(String(36), ForeignKey("incidents.id", ondelete="CASCADE"), index=True, nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), index=True, nullable=False)  # METRIC_ANOMALY, ALERT_TRIGGERED, LOG_ERROR, ACTION_EXECUTED
    description: Mapped[str] = mapped_column(Text, nullable=False)
    evidence: Mapped[Optional[dict]] = mapped_column(JSON, default=dict, nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True, nullable=False)


class MaintenanceWindow(Base):
    """Scheduled maintenance window / alert suppression rule."""
    __tablename__ = "maintenance_windows"

    organization_id: Mapped[Optional[str]] = mapped_column(String(36), index=True, nullable=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    target_hostname: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_by: Mapped[str] = mapped_column(String(128), default="sre", nullable=False)
