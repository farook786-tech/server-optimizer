from datetime import datetime, timezone
from typing import Optional
from sqlalchemy import Boolean, DateTime, Float, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column
from backend.app.models.base import Base


class SecurityEvent(Base):
    """
    Correlated Orion CyberShield security event.
    Distinguishes CONFIRMED_THREAT, SUSPICIOUS, INFRASTRUCTURE_ANOMALY, and NORMAL.
    """
    __tablename__ = "security_events"

    organization_id: Mapped[Optional[str]] = mapped_column(String(36), index=True, nullable=True)
    server_id: Mapped[Optional[str]] = mapped_column(String(64), index=True, nullable=True)
    hostname: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    classification: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    severity: Mapped[str] = mapped_column(String(16), index=True, default="LOW", nullable=False)
    risk_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, default=0.5, nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    evidence: Mapped[Optional[dict]] = mapped_column(JSON, default=dict, nullable=True)
    business_impact: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    recommended_investigation: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    safe_recovery: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="OPEN", index=True, nullable=False)
    detected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True, nullable=False
    )


class SecurityPolicy(Base):
    """
    Tenant-scoped CyberShield detection policy.
    Read-only monitoring is enforced by default; auto-containment disabled in public beta.
    """
    __tablename__ = "security_policies"

    organization_id: Mapped[Optional[str]] = mapped_column(String(36), index=True, nullable=True)
    name: Mapped[str] = mapped_column(String(128), default="Default CyberShield Policy", nullable=False)
    auth_failure_threshold: Mapped[int] = mapped_column(Integer, default=5, nullable=False)
    fim_directories: Mapped[Optional[list]] = mapped_column(JSON, default=list, nullable=True)
    suspicious_process_indicators: Mapped[Optional[list]] = mapped_column(JSON, default=list, nullable=True)
    antivirus_provider: Mapped[str] = mapped_column(String(32), default="none", nullable=False)
    read_only_mode: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    auto_contain_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class SecurityScanResult(Base):
    """Recorded result from an optional antivirus integration (Microsoft Defender / ClamAV)."""
    __tablename__ = "security_scan_results"

    organization_id: Mapped[Optional[str]] = mapped_column(String(36), index=True, nullable=True)
    server_id: Mapped[Optional[str]] = mapped_column(String(64), index=True, nullable=True)
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)  # AVAILABLE, UNAVAILABLE, CLEAN, THREAT_FOUND, ERROR
    findings: Mapped[Optional[dict]] = mapped_column(JSON, default=dict, nullable=True)
    scanned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True, nullable=False
    )
