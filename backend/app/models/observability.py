from datetime import datetime, timezone
from typing import Optional
from sqlalchemy import DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column
from backend.app.models.base import Base


class TelemetrySample(Base):
    """Persistent historical telemetry snapshot for multi-server retention and replay."""
    __tablename__ = "telemetry_samples"

    organization_id: Mapped[Optional[str]] = mapped_column(String(36), index=True, nullable=True)
    server_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    hostname: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    cpu_percent: Mapped[float] = mapped_column(Float, nullable=False)
    memory_percent: Mapped[float] = mapped_column(Float, nullable=False)
    disk_percent: Mapped[float] = mapped_column(Float, nullable=False)
    load_1m: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    net_rx_bps: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    net_tx_bps: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    data_source: Mapped[str] = mapped_column(String(32), default="ACTUAL", nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True, nullable=False
    )


class ObservabilityLog(Base):
    """Searchable structured application & infrastructure log entry with trace correlation."""
    __tablename__ = "observability_logs"

    organization_id: Mapped[Optional[str]] = mapped_column(String(36), index=True, nullable=True)
    service_name: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    hostname: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    level: Mapped[str] = mapped_column(String(16), default="INFO", index=True, nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    trace_id: Mapped[Optional[str]] = mapped_column(String(64), index=True, nullable=True)
    correlation_id: Mapped[Optional[str]] = mapped_column(String(64), index=True, nullable=True)
    attributes: Mapped[Optional[dict]] = mapped_column(JSON, default=dict, nullable=True)
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True, nullable=False
    )


class TraceSpan(Base):
    """OpenTelemetry-compatible distributed trace span."""
    __tablename__ = "trace_spans"

    organization_id: Mapped[Optional[str]] = mapped_column(String(36), index=True, nullable=True)
    trace_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    span_id: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    parent_span_id: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    service_name: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    operation_name: Mapped[str] = mapped_column(String(128), nullable=False)
    duration_ms: Mapped[float] = mapped_column(Float, nullable=False)
    status_code: Mapped[str] = mapped_column(String(16), default="OK", nullable=False)
    attributes: Mapped[Optional[dict]] = mapped_column(JSON, default=dict, nullable=True)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True, nullable=False
    )


class DeploymentEvent(Base):
    """Deployment and configuration change event correlated with anomalies and incidents."""
    __tablename__ = "deployment_events"

    organization_id: Mapped[Optional[str]] = mapped_column(String(36), index=True, nullable=True)
    service_name: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    version: Mapped[str] = mapped_column(String(64), nullable=False)
    environment: Mapped[str] = mapped_column(String(32), default="production", nullable=False)
    deployed_by: Mapped[str] = mapped_column(String(128), default="ci-cd", nullable=False)
    commit_sha: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    change_summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    deployed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True, nullable=False
    )
