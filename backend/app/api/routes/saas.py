import csv
import io
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
import uuid
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from backend.app.core.database import get_db
from backend.app.core.security import get_optional_auth_context, require_auth_context
from backend.app.models.audit import AuditLog
from backend.app.models.incident import Incident
from backend.app.models.recommendation import OptimizationRecommendation
from backend.app.models.server import Server
from backend.app.models.tenant import BillingRecord, Organization, SupportTicket, User
from backend.app.services.business_impact_service import BusinessImpactService
from backend.app.services.support_notifications import notify_support

router = APIRouter(prefix="/saas", tags=["Commercial SaaS, Billing Sandbox & Reports"])

PLANS = [
    {
        "tier": "trial",
        "name": "Free Trial (14 Days)",
        "monthly_price_usd": 0.0,
        "max_servers": 5,
        "data_retention_days": 14,
        "entitlements": {"orion_ai": True, "digital_twin": True, "automation": False},
    },
    {
        "tier": "pro",
        "name": "Pro SRE",
        "monthly_price_usd": 99.0,
        "max_servers": 50,
        "data_retention_days": 30,
        "entitlements": {"orion_ai": True, "digital_twin": True, "automation": True},
    },
    {
        "tier": "enterprise",
        "name": "Enterprise",
        "monthly_price_usd": 399.0,
        "max_servers": 500,
        "data_retention_days": 90,
        "entitlements": {"orion_ai": True, "digital_twin": True, "automation": True, "dedicated_sla": True},
    },
]


class SandboxCheckoutPayload(BaseModel):
    plan_tier: str
    gateway: str = Field(default="stripe_sandbox", pattern="^(stripe_sandbox|razorpay_sandbox)$")


class SupportTicketPayload(BaseModel):
    subject: str = Field(..., min_length=3, max_length=255)
    description: str = Field(..., min_length=5, max_length=2000)
    priority: str = Field(default="NORMAL", pattern="^(LOW|NORMAL|HIGH|URGENT)$")


class SupportStatusPayload(BaseModel):
    status: str = Field(..., pattern="^(OPEN|IN_PROGRESS|RESOLVED)$")


async def require_super_admin(
    ctx: Dict[str, Any] = Depends(require_auth_context),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    user = (await db.execute(select(User).where(User.id == ctx["sub"]))).scalar_one_or_none()
    if not user or not user.is_super_admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Super Admin privileges required")
    return ctx


@router.get("/plans", response_model=List[Dict[str, Any]])
async def list_subscription_plans() -> List[Dict[str, Any]]:
    return PLANS


@router.get("/billing", response_model=List[Dict[str, Any]])
async def list_billing_history(
    ctx: Dict[str, Any] = Depends(require_auth_context),
    db: AsyncSession = Depends(get_db),
) -> List[Dict[str, Any]]:
    rows = (
        await db.execute(
            select(BillingRecord)
            .where(BillingRecord.organization_id == ctx["org_id"])
            .order_by(desc(BillingRecord.created_at))
        )
    ).scalars().all()
    return [r.to_dict() for r in rows]


from backend.app.core.config import settings


@router.post("/billing/checkout-sandbox", response_model=Dict[str, Any], status_code=status.HTTP_201_CREATED)
async def create_sandbox_checkout(
    payload: SandboxCheckoutPayload,
    ctx: Dict[str, Any] = Depends(require_auth_context),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """
    Create a sandboxed Stripe or Razorpay checkout record.
    Disabled in production so sandbox checkout can never alter real entitlements.
    """
    if settings.is_production:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Sandbox checkout is disabled in production mode. Live payments require explicit approval.",
        )
    plan = next((p for p in PLANS if p["tier"] == payload.plan_tier), None)
    if not plan:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid plan_tier")

    org = (await db.execute(select(Organization).where(Organization.id == ctx["org_id"]))).scalar_one_or_none()
    if not org:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found")

    org.plan_tier = plan["tier"]
    org.max_servers = plan["max_servers"]
    org.data_retention_days = plan["data_retention_days"]
    org.entitlements = plan["entitlements"]
    org.subscription_status = "sandbox_active"

    record = BillingRecord(
        organization_id=org.id,
        plan_tier=plan["tier"],
        gateway=payload.gateway,
        amount_usd=plan["monthly_price_usd"],
        status="SANDBOX_COMPLETED",
        external_reference=f"sbx_{uuid.uuid4().hex[:12]}",
    )
    db.add(record)
    db.add(
        AuditLog(
            organization_id=org.id,
            actor=ctx["email"],
            action="SANDBOX_PLAN_UPDATED",
            resource_type="billing",
            details={"plan_tier": plan["tier"], "gateway": payload.gateway},
        )
    )
    await db.flush()
    return {"mode": "SANDBOX_ONLY", "billing_record": record.to_dict(), "organization": org.to_dict()}


@router.get("/support-tickets", response_model=List[Dict[str, Any]])
async def list_support_tickets(
    ctx: Dict[str, Any] = Depends(require_auth_context),
    db: AsyncSession = Depends(get_db),
) -> List[Dict[str, Any]]:
    stmt = select(SupportTicket).where(SupportTicket.organization_id == ctx["org_id"]).order_by(desc(SupportTicket.created_at)).limit(100)
    rows = (await db.execute(stmt)).scalars().all()
    return [r.to_dict() for r in rows]


@router.post("/support-tickets", response_model=Dict[str, Any], status_code=status.HTTP_201_CREATED)
async def create_support_ticket(
    payload: SupportTicketPayload,
    ctx: Dict[str, Any] = Depends(require_auth_context),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    ticket = SupportTicket(
        organization_id=ctx["org_id"],
        submitted_by=ctx["email"],
        subject=payload.subject,
        description=payload.description,
        priority=payload.priority,
    )
    db.add(ticket)
    await db.flush()
    result = ticket.to_dict()
    # Save before any external request, so webhook failure cannot lose a ticket.
    await db.commit()
    delivery = await notify_support(ticket.id, ticket.priority)
    return {**result, "notification_status": delivery}


@router.get("/admin/support-tickets", response_model=List[Dict[str, Any]])
async def admin_support_tickets(
    _: Dict[str, Any] = Depends(require_super_admin),
    db: AsyncSession = Depends(get_db),
    offset: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=100),
) -> List[Dict[str, Any]]:
    rows = (await db.execute(select(SupportTicket).order_by(desc(SupportTicket.created_at)).offset(offset).limit(limit))).scalars().all()
    return [row.to_dict() for row in rows]


@router.patch("/admin/support-tickets/{ticket_id}", response_model=Dict[str, Any])
async def update_support_ticket(
    ticket_id: str,
    payload: SupportStatusPayload,
    ctx: Dict[str, Any] = Depends(require_super_admin),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    ticket = await db.get(SupportTicket, ticket_id)
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")
    ticket.status = payload.status
    db.add(AuditLog(organization_id=ticket.organization_id, actor=ctx["email"], action="SUPPORT_STATUS_UPDATED", resource_type="support_ticket", resource_id=ticket.id, details={"status": payload.status}))
    await db.flush()
    return ticket.to_dict()


@router.get("/admin/overview", response_model=Dict[str, Any])
async def super_admin_overview(
    _: Dict[str, Any] = Depends(require_super_admin),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    orgs = (await db.execute(select(Organization))).scalars().all()
    total_users = (await db.execute(select(func.count(User.id)))).scalar() or 0
    total_servers = (await db.execute(select(func.count(Server.id)))).scalar() or 0
    total_incidents = (await db.execute(select(func.count(Incident.id)))).scalar() or 0
    return {
        "brand": "InfraMind by VMAKITEC",
        "total_organizations": len(orgs),
        "total_users": total_users,
        "total_servers": total_servers,
        "total_incidents": total_incidents,
        "organizations": [o.to_dict() for o in orgs],
    }


def _build_minimal_pdf(lines: List[str]) -> bytes:
    """Generate a valid single-page PDF 1.4 document with zero external dependencies."""
    escaped = [line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") for line in lines[:40]]
    text_ops = ["BT", "/F1 11 Tf", "50 760 Td", "15 TL"]
    for idx, ln in enumerate(escaped):
        if idx == 0:
            text_ops.append(f"({ln}) Tj")
        else:
            text_ops.append(f"T* ({ln}) Tj")
    text_ops.append("ET")
    stream_bytes = "\n".join(text_ops).encode("latin-1", errors="replace")

    objs = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >> endobj\n",
        f"4 0 obj << /Length {len(stream_bytes)} >> stream\n".encode("ascii") + stream_bytes + b"\nendstream endobj\n",
        b"5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n",
    ]
    buf = bytearray(b"%PDF-1.4\n")
    offsets = []
    for obj in objs:
        offsets.append(len(buf))
        buf.extend(obj)
    xref_pos = len(buf)
    buf.extend(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode("ascii"))
    for off in offsets:
        buf.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    buf.extend(f"trailer << /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii"))
    return bytes(buf)


@router.get("/reports/export")
async def export_infrastructure_report(
    format: str = Query("csv", pattern="^(csv|pdf)$"),
    ctx: Optional[Dict[str, Any]] = Depends(get_optional_auth_context),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Export tenant-scoped infrastructure, incident, and SLA report as CSV or PDF."""
    org_id = ctx["org_id"] if ctx else None
    srv_stmt = select(Server)
    inc_stmt = select(Incident)
    if org_id:
        srv_stmt = srv_stmt.where(Server.organization_id == org_id)
        inc_stmt = inc_stmt.where(Incident.organization_id == org_id)

    servers = (await db.execute(srv_stmt)).scalars().all()
    incidents = (await db.execute(inc_stmt)).scalars().all()
    impact = await BusinessImpactService.compute_executive_summary(db, organization_id=org_id)

    if format == "csv":
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow(["Section", "Name/Title", "Status", "Environment/Severity", "Details"])
        writer.writerow(["SLA", "Availability", f"{impact['availability_percent']}%", f"Target {impact['sla_target_percent']}%", f"Impact ${impact['estimated_business_impact_usd']}"])
        for s in servers:
            writer.writerow(["Server", s.hostname, s.status, s.environment, f"{s.ip_address} ({s.os})"])
        for inc in incidents:
            writer.writerow(["Incident", inc.title, inc.status, inc.severity, inc.summary or ""])
        return Response(
            content=out.getvalue(),
            media_type="text/csv",
            headers={"Content-Disposition": "attachment; filename=inframind-report.csv"},
        )

    lines = [
        "InfraMind by VMAKITEC - Infrastructure & Reliability Report",
        f"Generated: {datetime.now(timezone.utc).isoformat()}",
        f"SLA Availability: {impact['availability_percent']}% (Target: {impact['sla_target_percent']}%)",
        f"Open Incidents: {impact['open_incidents']} | Total: {impact['incident_count']} | Est. Impact: ${impact['estimated_business_impact_usd']}",
        f"Monitored Servers: {len(servers)}",
        "--- Servers ---",
    ]
    for s in servers[:15]:
        lines.append(f"- {s.hostname} | {s.ip_address} | {s.status} | {s.environment}")
    lines.append("--- Incidents ---")
    for inc in incidents[:15]:
        lines.append(f"- [{inc.severity}] {inc.title} ({inc.status})")

    pdf_bytes = _build_minimal_pdf(lines)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": "attachment; filename=inframind-report.pdf"},
    )
