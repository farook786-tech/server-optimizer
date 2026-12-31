from datetime import datetime, timezone
from enum import Enum
from typing import Optional
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, String
from sqlalchemy.orm import Mapped, mapped_column
from backend.app.models.base import Base


class UserRole(str, Enum):
    OWNER = "owner"
    ADMIN = "admin"
    SRE = "sre"
    OPERATOR = "operator"
    VIEWER = "viewer"


class Organization(Base):
    """Multi-tenant enterprise workspace/organization."""
    __tablename__ = "organizations"

    name: Mapped[str] = mapped_column(String(128), nullable=False)
    slug: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    plan_tier: Mapped[str] = mapped_column(String(32), default="trial", nullable=False)
    subscription_status: Mapped[str] = mapped_column(String(32), default="trialing", nullable=False)
    trial_ends_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    data_retention_days: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    max_servers: Mapped[int] = mapped_column(Integer, default=100, nullable=False)
    hourly_downtime_cost_usd: Mapped[float] = mapped_column(Float, default=1500.0, nullable=False)
    sla_target_percent: Mapped[float] = mapped_column(Float, default=99.9, nullable=False)
    automation_kill_switch: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    entitlements: Mapped[Optional[dict]] = mapped_column(JSON, default=dict, nullable=True)


class User(Base):
    """Organization-scoped user with RBAC role."""
    __tablename__ = "users"

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), index=True, nullable=False
    )
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(128), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(32), default=UserRole.SRE.value, nullable=False)
    is_super_admin: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    last_login_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class AgentApiKey(Base):
    """Rotatable, revocable API credentials for monitoring agents."""
    __tablename__ = "agent_api_keys"

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    key_prefix: Mapped[str] = mapped_column(String(24), index=True, nullable=False)
    key_hash: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    last_used_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class UsageMetric(Base):
    """Tenant usage metering record (samples ingested, API calls, remediation runs)."""
    __tablename__ = "usage_metrics"

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), index=True, nullable=False
    )
    metric_name: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    quantity: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True, nullable=False
    )


class BillingRecord(Base):
    """Subscription & sandboxed payment gateway history (Stripe/Razorpay sandbox)."""
    __tablename__ = "billing_records"

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), index=True, nullable=False
    )
    plan_tier: Mapped[str] = mapped_column(String(32), nullable=False)
    gateway: Mapped[str] = mapped_column(String(32), default="stripe_sandbox", nullable=False)
    amount_usd: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="SANDBOX_PENDING", nullable=False)
    external_reference: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)


class SupportTicket(Base):
    """Customer support & incident escalation ticket."""
    __tablename__ = "support_tickets"

    organization_id: Mapped[Optional[str]] = mapped_column(String(36), index=True, nullable=True)
    submitted_by: Mapped[str] = mapped_column(String(255), nullable=False)
    subject: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(String(2000), nullable=False)
    priority: Mapped[str] = mapped_column(String(32), default="NORMAL", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="OPEN", nullable=False)
