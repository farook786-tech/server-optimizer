from datetime import datetime, timezone
from typing import Optional
from sqlalchemy import DateTime, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column
from backend.app.models.base import Base


class AuditLog(Base):
    """
    Immutable Audit Log entity.
    Tracks all administrative actions, policy gates, and automated infrastructure executions.
    """
    __tablename__ = "audit_logs"

    organization_id: Mapped[Optional[str]] = mapped_column(String(36), index=True, nullable=True)
    actor: Mapped[str] = mapped_column(String(128), default="system", index=True, nullable=False)
    action: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    resource_type: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    resource_id: Mapped[Optional[str]] = mapped_column(String(64), index=True, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="SUCCESS", nullable=False)
    details: Mapped[Optional[dict]] = mapped_column(JSON, default=dict, nullable=True)
    ip_address: Mapped[Optional[str]] = mapped_column(String(45), nullable=True)
