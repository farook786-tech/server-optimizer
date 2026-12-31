from typing import Any, Dict, List, Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from backend.app.models.incident import Incident, IncidentEvent
from backend.app.models.observability import TelemetrySample


class IncidentReplayService:
    """
    Incident Time Machine & Replay Engine.
    Replays actual recorded IncidentEvent records and TelemetrySample history.
    Never fabricates synthetic telemetry when historical samples are unavailable.
    """

    @staticmethod
    async def generate_incident_replay(
        db: AsyncSession,
        incident_id: str,
    ) -> Optional[Dict[str, Any]]:
        inc = (await db.execute(select(Incident).where(Incident.id == incident_id))).scalar_one_or_none()
        if not inc:
            return None

        events = (
            await db.execute(
                select(IncidentEvent)
                .where(IncidentEvent.incident_id == incident_id)
                .order_by(IncidentEvent.occurred_at)
            )
        ).scalars().all()

        samples = (
            await db.execute(
                select(TelemetrySample)
                .where(TelemetrySample.server_id == inc.server_id)
                .order_by(TelemetrySample.recorded_at)
                .limit(20)
            )
        ).scalars().all()

        stages: List[Dict[str, Any]] = []
        for idx, ev in enumerate(events, start=1):
            sample = samples[min(idx - 1, len(samples) - 1)] if samples else None
            stages.append({
                "step": idx,
                "phase": ev.event_type,
                "timestamp": ev.occurred_at.isoformat(),
                "status": inc.status,
                "telemetry": {
                    "cpu": sample.cpu_percent if sample else None,
                    "memory": sample.memory_percent if sample else None,
                    "disk": sample.disk_percent if sample else None,
                    "data_source": "ACTUAL" if sample else "UNAVAILABLE",
                },
                "summary": ev.description,
                "evidence": ev.evidence or {},
            })

        return {
            "incident_id": inc.id,
            "title": inc.title,
            "severity": inc.severity,
            "status": inc.status,
            "total_stages": len(stages),
            "replay_stages": stages,
        }
