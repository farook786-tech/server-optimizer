from datetime import datetime, timezone
from typing import Optional
from sqlalchemy import Boolean, DateTime, ForeignKey, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column
from backend.app.models.base import Base


class NotificationIntegration(Base):
    """Configured alert/incident notification integration (Slack, Teams, Email, Webhook)."""
    __tablename__ = "notification_integrations"

    organization_id: Mapped[Optional[str]] = mapped_column(String(36), index=True, nullable=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    provider: Mapped[str] = mapped_column(String(32), index=True, nullable=False)  # slack, teams, email, webhook
    endpoint_url: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    config: Mapped[Optional[dict]] = mapped_column(JSON, default=dict, nullable=True)
    last_test_status: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    last_tested_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class NotificationDelivery(Base):
    """Transparent delivery log for every notification dispatch or connection test."""
    __tablename__ = "notification_deliveries"

    integration_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("notification_integrations.id", ondelete="CASCADE"), index=True, nullable=False
    )
    incident_id: Mapped[Optional[str]] = mapped_column(String(36), index=True, nullable=True)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)  # VALIDATED, NOT_CONFIGURED, FAILED; DELIVERED only after real transport
    status_detail: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    delivered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
