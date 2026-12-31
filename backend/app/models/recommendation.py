from datetime import datetime, timezone
from enum import Enum
from typing import Optional
from sqlalchemy import DateTime, Float, ForeignKey, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column
from backend.app.models.base import Base


class RecommendationStatus(str, Enum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    EXECUTED = "EXECUTED"
    FAILED = "FAILED"
    VERIFIED = "VERIFIED"


class ActionRiskLevel(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class OptimizationRecommendation(Base):
    """
    Generated remediation or cost optimization recommendation with full evidence trail.
    """
    __tablename__ = "recommendations"

    server_id: Mapped[str] = mapped_column(String(36), ForeignKey("servers.id", ondelete="CASCADE"), index=True, nullable=False)
    incident_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("incidents.id", ondelete="SET NULL"), nullable=True)
    category: Mapped[str] = mapped_column(String(64), nullable=False)  # CAPACITY, PROCESS_KILL, SERVICE_RESTART, CACHE_CLEAR
    action_type: Mapped[str] = mapped_column(String(64), nullable=False)  # restart_service, kill_process, clear_cache
    target_resource: Mapped[str] = mapped_column(String(128), nullable=False)
    
    # Evidence & Impact
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    evidence: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    expected_impact: Mapped[str] = mapped_column(Text, nullable=False)
    confidence_score: Mapped[float] = mapped_column(Float, default=0.85, nullable=False)
    risk_level: Mapped[str] = mapped_column(String(16), default=ActionRiskLevel.LOW.value, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default=RecommendationStatus.PENDING.value, index=True, nullable=False)
    
    # Execution & Verification
    approved_by: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    executed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    execution_result: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    verification_metrics: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
