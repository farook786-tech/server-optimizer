"""Add Orion CyberShield tables.

Revision ID: 0003_cybershield_schema
Revises: 0002_add_tenant_and_saas_columns
Create Date: 2027-01-01
"""
from alembic import op
import sqlalchemy as sa

revision = "0003_cybershield_schema"
down_revision = "0002_add_tenant_and_saas_columns"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing = set(inspector.get_table_names())

    if "security_events" not in existing:
        op.create_table(
            "security_events",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("organization_id", sa.String(36), index=True, nullable=True),
            sa.Column("server_id", sa.String(64), index=True, nullable=True),
            sa.Column("hostname", sa.String(255), index=True, nullable=False),
            sa.Column("event_type", sa.String(64), index=True, nullable=False),
            sa.Column("classification", sa.String(32), index=True, nullable=False),
            sa.Column("severity", sa.String(16), index=True, nullable=False),
            sa.Column("risk_score", sa.Float(), nullable=False, server_default="0"),
            sa.Column("confidence", sa.Float(), nullable=False, server_default="0.5"),
            sa.Column("title", sa.String(255), nullable=False),
            sa.Column("summary", sa.Text(), nullable=False),
            sa.Column("evidence", sa.JSON(), nullable=True),
            sa.Column("business_impact", sa.Text(), nullable=True),
            sa.Column("recommended_investigation", sa.Text(), nullable=True),
            sa.Column("safe_recovery", sa.Text(), nullable=True),
            sa.Column("status", sa.String(32), index=True, nullable=False, server_default="OPEN"),
            sa.Column("detected_at", sa.DateTime(timezone=True), index=True, nullable=False),
        )

    if "security_policies" not in existing:
        op.create_table(
            "security_policies",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("organization_id", sa.String(36), index=True, nullable=True),
            sa.Column("name", sa.String(128), nullable=False),
            sa.Column("auth_failure_threshold", sa.Integer(), nullable=False, server_default="5"),
            sa.Column("fim_directories", sa.JSON(), nullable=True),
            sa.Column("suspicious_process_indicators", sa.JSON(), nullable=True),
            sa.Column("antivirus_provider", sa.String(32), nullable=False, server_default="none"),
            sa.Column("read_only_mode", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("auto_contain_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        )

    if "security_scan_results" not in existing:
        op.create_table(
            "security_scan_results",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("organization_id", sa.String(36), index=True, nullable=True),
            sa.Column("server_id", sa.String(64), index=True, nullable=True),
            sa.Column("provider", sa.String(32), nullable=False),
            sa.Column("status", sa.String(32), nullable=False),
            sa.Column("findings", sa.JSON(), nullable=True),
            sa.Column("scanned_at", sa.DateTime(timezone=True), index=True, nullable=False),
        )


def downgrade() -> None:
    # Retain security audit tables on downgrade to avoid accidental data loss.
    pass
