"""Additive tenant and SaaS columns for upgrading existing InfraMind schemas.

Revision ID: 0002_add_tenant_and_saas_columns
Revises: 0001_initial_schema
Create Date: 2026-12-31
"""
from alembic import op
import sqlalchemy as sa

revision = "0002_add_tenant_and_saas_columns"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def _add_column_if_missing(inspector, table_name: str, column: sa.Column) -> None:
    if table_name not in inspector.get_table_names():
        return
    existing = {c["name"] for c in inspector.get_columns(table_name)}
    if column.name not in existing:
        op.add_column(table_name, column)


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    _add_column_if_missing(inspector, "servers", sa.Column("organization_id", sa.String(36), nullable=True))
    _add_column_if_missing(inspector, "audit_logs", sa.Column("organization_id", sa.String(36), nullable=True))
    _add_column_if_missing(inspector, "incidents", sa.Column("organization_id", sa.String(36), nullable=True))
    _add_column_if_missing(inspector, "incidents", sa.Column("assigned_to", sa.String(128), nullable=True))
    _add_column_if_missing(inspector, "incidents", sa.Column("acknowledged_by", sa.String(128), nullable=True))
    _add_column_if_missing(inspector, "incidents", sa.Column("acknowledged_at", sa.DateTime(timezone=True), nullable=True))
    _add_column_if_missing(inspector, "incidents", sa.Column("dedup_key", sa.String(128), nullable=True))
    _add_column_if_missing(inspector, "incidents", sa.Column("postmortem", sa.JSON(), nullable=True))
    _add_column_if_missing(inspector, "organizations", sa.Column("subscription_status", sa.String(32), server_default="trialing", nullable=False))
    _add_column_if_missing(inspector, "organizations", sa.Column("trial_ends_at", sa.DateTime(timezone=True), nullable=True))
    _add_column_if_missing(inspector, "organizations", sa.Column("data_retention_days", sa.Integer(), server_default="14", nullable=False))
    _add_column_if_missing(inspector, "users", sa.Column("is_super_admin", sa.Boolean(), server_default=sa.false(), nullable=False))


def downgrade() -> None:
    # Additive columns retained on downgrade to avoid accidental data loss.
    pass
