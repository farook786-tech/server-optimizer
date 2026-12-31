from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession
from backend.app.core.logging import logger
from backend.app.models.incident import (
    Incident,
    IncidentEvent,
    IncidentSeverity,
    IncidentStatus,
)


class IncidentIntelligenceService:
    """
    Incident Engine with temporal event correlation and root cause hypothesis scoring.
    """
    @staticmethod
    async def create_incident(
        db: AsyncSession,
        server_id: str,
        title: str,
        summary: str,
        severity: IncidentSeverity = IncidentSeverity.P2_HIGH,
        affected_services: Optional[List[str]] = None,
        candidate_root_causes: Optional[List[Dict[str, Any]]] = None
    ) -> Incident:
        """Create and persist a new correlated infrastructure incident."""
        incident = Incident(
            server_id=server_id,
            title=title,
            summary=summary,
            severity=severity.value,
            status=IncidentStatus.OPEN.value,
            affected_services=affected_services or ["InfraMind Core API"],
            candidate_root_causes=candidate_root_causes or [],
            started_at=datetime.now(timezone.utc),
        )
        db.add(incident)
        await db.flush()
        await db.refresh(incident)

        # Record first timeline event
        event = IncidentEvent(
            incident_id=incident.id,
            event_type="INCIDENT_OPENED",
            description=f"Incident declared: {title}",
            evidence={"summary": summary, "severity": severity.value},
            occurred_at=datetime.now(timezone.utc),
        )
        db.add(event)
        await db.flush()
        logger.warning(f"Created Incident [{incident.id}]: {title}")
        return incident

    @staticmethod
    async def add_incident_event(
        db: AsyncSession,
        incident_id: str,
        event_type: str,
        description: str,
        evidence: Optional[Dict[str, Any]] = None
    ) -> IncidentEvent:
        """Append an event to the incident timeline."""
        event = IncidentEvent(
            incident_id=incident_id,
            event_type=event_type,
            description=description,
            evidence=evidence or {},
            occurred_at=datetime.now(timezone.utc),
        )
        db.add(event)
        await db.flush()
        await db.refresh(event)
        return event

    @staticmethod
    async def list_incidents(
        db: AsyncSession,
        status: Optional[str] = None,
        organization_id: Optional[str] = None,
    ) -> List[Incident]:
        """Fetch incidents with optional status and tenant filtering."""
        stmt = select(Incident).order_by(desc(Incident.started_at))
        if organization_id is not None:
            stmt = stmt.where(Incident.organization_id == organization_id)
        if status:
            stmt = stmt.where(Incident.status == status)
        res = await db.execute(stmt)
        return list(res.scalars().all())

    @staticmethod
    async def get_incident_details(db: AsyncSession, incident_id: str) -> Optional[Dict[str, Any]]:
        """Fetch incident along with its ordered timeline events."""
        stmt = select(Incident).where(Incident.id == incident_id)
        res = await db.execute(stmt)
        incident = res.scalar_one_or_none()
        if not incident:
            return None

        events_stmt = select(IncidentEvent).where(IncidentEvent.incident_id == incident_id).order_by(IncidentEvent.occurred_at)
        events_res = await db.execute(events_stmt)
        events = list(events_res.scalars().all())

        return {
            "incident": incident.to_dict(),
            "timeline": [
                {
                    "id": e.id,
                    "event_type": e.event_type,
                    "description": e.description,
                    "evidence": e.evidence,
                    "occurred_at": e.occurred_at.isoformat(),
                }
                for e in events
            ]
        }

    @staticmethod
    async def create_or_deduplicate_incident(
        db: AsyncSession,
        server_id: str,
        title: str,
        summary: str,
        dedup_key: str,
        severity: IncidentSeverity = IncidentSeverity.P2_HIGH,
        organization_id: Optional[str] = None,
    ) -> tuple[Incident, bool]:
        """Create a new incident or attach an event to an existing OPEN/INVESTIGATING incident with the same dedup_key."""
        existing = (
            await db.execute(
                select(Incident).where(
                    Incident.dedup_key == dedup_key,
                    Incident.status.in_([IncidentStatus.OPEN.value, IncidentStatus.INVESTIGATING.value]),
                )
            )
        ).scalar_one_or_none()

        if existing:
            await IncidentIntelligenceService.add_incident_event(
                db,
                existing.id,
                event_type="ALERT_DEDUPLICATED",
                description=f"Correlated repeat signal: {summary}",
                evidence={"dedup_key": dedup_key},
            )
            return existing, False

        inc = await IncidentIntelligenceService.create_incident(
            db,
            server_id=server_id,
            title=title,
            summary=summary,
            severity=severity,
        )
        inc.dedup_key = dedup_key
        inc.organization_id = organization_id
        await db.flush()
        return inc, True

    @staticmethod
    async def acknowledge_incident(db: AsyncSession, incident_id: str, actor: str) -> Optional[Incident]:
        inc = (await db.execute(select(Incident).where(Incident.id == incident_id))).scalar_one_or_none()
        if not inc:
            return None
        inc.acknowledged_by = actor
        inc.acknowledged_at = datetime.now(timezone.utc)
        if inc.status == IncidentStatus.OPEN.value:
            inc.status = IncidentStatus.INVESTIGATING.value
        await IncidentIntelligenceService.add_incident_event(
            db, inc.id, "INCIDENT_ACKNOWLEDGED", f"Acknowledged by {actor}", {"actor": actor}
        )
        await db.flush()
        await db.refresh(inc)
        return inc

    @staticmethod
    async def assign_incident(db: AsyncSession, incident_id: str, assignee: str, actor: str) -> Optional[Incident]:
        inc = (await db.execute(select(Incident).where(Incident.id == incident_id))).scalar_one_or_none()
        if not inc:
            return None
        inc.assigned_to = assignee
        await IncidentIntelligenceService.add_incident_event(
            db, inc.id, "INCIDENT_ASSIGNED", f"Assigned to {assignee} by {actor}", {"assignee": assignee}
        )
        await db.flush()
        await db.refresh(inc)
        return inc

    @staticmethod
    async def resolve_incident(db: AsyncSession, incident_id: str, actor: str, resolution_note: str = "") -> Optional[Incident]:
        inc = (await db.execute(select(Incident).where(Incident.id == incident_id))).scalar_one_or_none()
        if not inc:
            return None
        inc.status = IncidentStatus.RESOLVED.value
        inc.resolved_at = datetime.now(timezone.utc)
        await IncidentIntelligenceService.add_incident_event(
            db, inc.id, "INCIDENT_RESOLVED", resolution_note or f"Resolved by {actor}", {"actor": actor}
        )
        await db.flush()
        await db.refresh(inc)
        return inc

    @staticmethod
    async def generate_postmortem(db: AsyncSession, incident_id: str) -> Optional[Dict[str, Any]]:
        details = await IncidentIntelligenceService.get_incident_details(db, incident_id)
        if not details:
            return None
        inc_dict = details["incident"]
        timeline = details["timeline"]
        started_raw = inc_dict["started_at"]
        started = started_raw if isinstance(started_raw, datetime) else datetime.fromisoformat(started_raw)
        resolved_raw = inc_dict.get("resolved_at")
        resolved = (
            (resolved_raw if isinstance(resolved_raw, datetime) else datetime.fromisoformat(resolved_raw))
            if resolved_raw
            else None
        )
        if started.tzinfo is None:
            started = started.replace(tzinfo=timezone.utc)
        if resolved and resolved.tzinfo is None:
            resolved = resolved.replace(tzinfo=timezone.utc)
        duration_min = round((resolved - started).total_seconds() / 60.0, 2) if resolved else None

        # Recurrence count for same server & title
        recurrence_rows = (
            await db.execute(
                select(Incident).where(
                    Incident.server_id == inc_dict["server_id"],
                    Incident.title == inc_dict["title"],
                )
            )
        ).scalars().all()

        postmortem = {
            "incident_id": incident_id,
            "title": inc_dict["title"],
            "severity": inc_dict["severity"],
            "status": inc_dict["status"],
            "duration_minutes": duration_min,
            "recurrence_count": len(recurrence_rows),
            "timeline_event_count": len(timeline),
            "summary": inc_dict.get("summary"),
            "root_causes": inc_dict.get("candidate_root_causes") or [],
            "timeline": timeline,
            "generated_at": datetime.now(timezone.utc).isoformat(),
        }
        inc_obj = (await db.execute(select(Incident).where(Incident.id == incident_id))).scalar_one_or_none()
        if inc_obj:
            inc_obj.postmortem = postmortem
            await db.flush()
        return postmortem
