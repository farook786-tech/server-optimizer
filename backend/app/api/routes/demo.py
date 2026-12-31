from datetime import datetime, timezone
from typing import Any, Dict
import uuid
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from backend.app.core.config import settings
from backend.app.core.database import get_db
from backend.app.core.security import hash_password
from backend.app.models.incident import IncidentSeverity
from backend.app.models.observability import TelemetrySample
from backend.app.models.tenant import Organization, User, UserRole
from backend.app.schemas.server import ServerCreate, ServerEnvironment
from backend.app.services.incident_service import IncidentIntelligenceService
from backend.app.services.recommendation_service import RecommendationEngine
from backend.app.services.server_service import ServerService
from backend.app.services.telemetry_buffer import telemetry_buffer

router = APIRouter(prefix="/demo", tags=["Simulated Business Demo Workspace"])


@router.post("/seed-scenarios", response_model=Dict[str, Any])
async def seed_demo_scenarios(db: AsyncSession = Depends(get_db)) -> Dict[str, Any]:
    """
    Creates an isolated, clearly labeled SIMULATED_DEMO_WORKSPACE organization
    containing Scenarios A (Disk), B (Memory), C (Service Outage), and D (Underutilized).
    Strictly separated from real customer organizations.
    """
    if settings.is_production:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Demo scenario seeding is disabled in production mode.",
        )

    slug = f"demo-sandbox-{uuid.uuid4().hex[:6]}"
    org = Organization(
        name="InfraMind Demo Sandbox (Simulated)",
        slug=slug,
        plan_tier="trial",
        max_servers=10,
        entitlements={"simulated_demo": True, "orion_ai": True},
    )
    db.add(org)
    await db.flush()

    demo_user = User(
        organization_id=org.id,
        email=f"demo-{uuid.uuid4().hex[:5]}@inframind.local",
        full_name="Demo SRE Operator",
        password_hash=hash_password("DemoPassword!123"),
        role=UserRole.OWNER.value,
    )
    db.add(demo_user)

    scenarios = [
        ("demo-disk-01", "10.200.0.11", "Scenario A: Increasing Disk Consumption", 40.0, 55.0, [78.0, 82.0, 86.0, 90.0, 92.5], IncidentSeverity.P2_HIGH),
        ("demo-mem-02", "10.200.0.12", "Scenario B: Memory Pressure & Process Growth", 52.0, 93.0, [42.0, 42.0, 42.0, 42.0, 42.0], IncidentSeverity.P1_CRITICAL),
        ("demo-outage-03", "10.200.0.13", "Scenario C: Service Outage & Dependency Impact", 95.0, 88.0, [50.0, 50.0, 50.0, 50.0, 50.0], IncidentSeverity.P1_CRITICAL),
        ("demo-idle-04", "10.200.0.14", "Scenario D: Underutilized Infrastructure", 4.5, 12.0, [18.0, 18.0, 18.0, 18.0, 18.0], None),
    ]

    created = []
    for host, ip, title, cpu, mem, disk_series, sev in scenarios:
        srv = await ServerService.create_server(
            db,
            ServerCreate(
                hostname=f"{host}-{slug[-4:]}",
                ip_address=ip,
                os="Linux Ubuntu 24.04 (Simulated)",
                environment=ServerEnvironment.STAGING,
                cpu_cores=8,
                total_memory_mb=32768,
                total_disk_gb=500,
                tags={"data_source": "SIMULATED_DEMO"},
            ),
            organization_id=org.id,
        )
        for d_val in disk_series:
            telemetry_buffer.record_sample(
                srv.id,
                {"hostname": srv.hostname, "cpu": {"utilization_percent": cpu}, "memory": {"utilization_percent": mem}, "disk": {"utilization_percent": d_val}},
                update_primary=False,
            )
            db.add(
                TelemetrySample(
                    organization_id=org.id,
                    server_id=srv.id,
                    hostname=srv.hostname,
                    cpu_percent=cpu,
                    memory_percent=mem,
                    disk_percent=d_val,
                    data_source="SIMULATED_DEMO",
                )
            )
        inc_id = None
        if sev:
            inc, _ = await IncidentIntelligenceService.create_or_deduplicate_incident(
                db,
                server_id=srv.id,
                title=title,
                summary=f"[SIMULATED] CPU {cpu}%, Memory {mem}%, Disk {disk_series[-1]}%",
                dedup_key=f"{srv.id}:demo",
                severity=sev,
                organization_id=org.id,
            )
            inc_id = inc.id
        recs = await RecommendationEngine.generate_recommendations(
            db,
            server_id=srv.id,
            cpu_utilization=cpu,
            memory_utilization=mem,
            disk_utilization=disk_series[-1],
            top_process={"pid": 9001, "name": "simulated-worker", "cpu_percent": cpu},
        )
        created.append({
            "scenario": title,
            "server_id": srv.id,
            "hostname": srv.hostname,
            "incident_id": inc_id,
            "recommendations": [r.action_type for r in recs],
            "data_source": "SIMULATED_DEMO",
        })

    await db.flush()
    return {
        "workspace": org.name,
        "organization_id": org.id,
        "demo_email": demo_user.email,
        "data_source": "SIMULATED_DEMO",
        "scenarios": created,
    }
