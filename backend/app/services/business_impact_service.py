from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from backend.app.models.incident import Incident, IncidentStatus
from backend.app.models.server import Server, ServerStatus
from backend.app.models.tenant import Organization


class BusinessImpactService:
    """
    Translates infrastructure incidents, downtime, and telemetry into
    executive SLA/SLO, error budget, MTTD/MTTR, and customer-configured financial impact.
    """

    @staticmethod
    async def compute_executive_summary(
        db: AsyncSession,
        organization_id: Optional[str] = None,
        window_days: int = 30,
        configured_hourly_cost_usd: Optional[float] = None,
        configured_sla_target: Optional[float] = None,
    ) -> Dict[str, Any]:
        hourly_cost = configured_hourly_cost_usd if configured_hourly_cost_usd is not None else 1500.0
        sla_target = configured_sla_target if configured_sla_target is not None else 99.9

        if organization_id:
            org = (
                await db.execute(select(Organization).where(Organization.id == organization_id))
            ).scalar_one_or_none()
            if org:
                if configured_hourly_cost_usd is None:
                    hourly_cost = org.hourly_downtime_cost_usd
                if configured_sla_target is None:
                    sla_target = org.sla_target_percent

        since = datetime.now(timezone.utc) - timedelta(days=window_days)
        inc_stmt = select(Incident).where(Incident.started_at >= since)
        srv_stmt = select(Server)
        if organization_id:
            inc_stmt = inc_stmt.where(Incident.organization_id == organization_id)
            srv_stmt = srv_stmt.where(Server.organization_id == organization_id)
        incidents = (await db.execute(inc_stmt)).scalars().all()
        servers = (await db.execute(srv_stmt)).scalars().all()

        total_window_minutes = window_days * 24 * 60
        downtime_minutes = 0.0
        mttd_samples = []
        mttr_samples = []

        now = datetime.now(timezone.utc)
        for inc in incidents:
            started = inc.started_at if inc.started_at.tzinfo else inc.started_at.replace(tzinfo=timezone.utc)
            end = (
                (inc.resolved_at if inc.resolved_at.tzinfo else inc.resolved_at.replace(tzinfo=timezone.utc))
                if inc.resolved_at
                else now
            )
            dur_min = max((end - started).total_seconds() / 60.0, 0.0)
            if inc.severity in ("P1_CRITICAL", "P2_HIGH"):
                downtime_minutes += dur_min
            if inc.acknowledged_at:
                ack = inc.acknowledged_at if inc.acknowledged_at.tzinfo else inc.acknowledged_at.replace(tzinfo=timezone.utc)
                mttd_samples.append(max((ack - started).total_seconds() / 60.0, 0.0))
            if inc.resolved_at:
                mttr_samples.append(dur_min)

        availability_pct = round(max(0.0, 100.0 - (downtime_minutes / total_window_minutes) * 100.0), 4)
        allowed_downtime_min = total_window_minutes * ((100.0 - sla_target) / 100.0)
        error_budget_consumed_pct = (
            round(min(100.0, (downtime_minutes / allowed_downtime_min) * 100.0), 2)
            if allowed_downtime_min > 0
            else (100.0 if downtime_minutes > 0 else 0.0)
        )

        mttd_min = round(sum(mttd_samples) / len(mttd_samples), 2) if mttd_samples else None
        mttr_min = round(sum(mttr_samples) / len(mttr_samples), 2) if mttr_samples else None
        estimated_impact_usd = round((downtime_minutes / 60.0) * hourly_cost, 2)

        healthy_servers = sum(1 for s in servers if s.status == ServerStatus.HEALTHY.value)
        return {
            "window_days": window_days,
            "sla_target_percent": sla_target,
            "availability_percent": availability_pct,
            "sla_compliant": availability_pct >= sla_target,
            "error_budget_allowed_minutes": round(allowed_downtime_min, 2),
            "error_budget_consumed_percent": error_budget_consumed_pct,
            "downtime_minutes": round(downtime_minutes, 2),
            "incident_count": len(incidents),
            "open_incidents": sum(1 for i in incidents if i.status != IncidentStatus.RESOLVED.value),
            "mttd_minutes": mttd_min,
            "mttr_minutes": mttr_min,
            "configured_hourly_downtime_cost_usd": hourly_cost,
            "estimated_business_impact_usd": estimated_impact_usd,
            "fleet_summary": {
                "total_servers": len(servers),
                "healthy_servers": healthy_servers,
            },
        }
