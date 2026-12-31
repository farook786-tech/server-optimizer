import asyncio
from datetime import datetime, timezone
import smtplib
from email.message import EmailMessage
from typing import Any, Dict, List, Optional
import httpx
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession
from backend.app.core.database import get_db
from backend.app.core.security import (
    get_optional_auth_context,
    redact_sensitive_data,
    validate_outbound_url,
)
from backend.app.models.integration import NotificationDelivery, NotificationIntegration

router = APIRouter(prefix="/integrations", tags=["Notification Integrations"])


class IntegrationCreatePayload(BaseModel):
    name: str
    provider: str  # slack, teams, email, telegram, webhook
    endpoint_url: Optional[str] = None
    severity_filter: List[str] = Field(default_factory=lambda: ["P1_CRITICAL", "P2_HIGH", "P3_MEDIUM", "P4_LOW"])
    config: Optional[Dict[str, Any]] = None


async def _deliver_to_provider(item: NotificationIntegration, title: str, message: str, severity: str = "INFO") -> tuple[str, str]:
    provider = item.provider.lower()
    cfg = item.config or {}

    if provider == "email":
        smtp_host = cfg.get("smtp_host")
        smtp_port = int(cfg.get("smtp_port", 587))
        to_addr = cfg.get("to_email")
        from_addr = cfg.get("from_email", "alerts@inframind.vmakitec.com")
        if not smtp_host or not to_addr:
            return "FAILED", "Missing smtp_host or to_email in email integration config"
        # Protect outbound SMTP connections against SSRF to internal/metadata hosts in production
        validate_outbound_url(f"http://{smtp_host}:{smtp_port}")
        try:
            msg = EmailMessage()
            msg["Subject"] = f"[InfraMind {severity}] {title}"
            msg["From"] = from_addr
            msg["To"] = to_addr
            msg.set_content(message)

            def _send():
                with smtplib.SMTP(smtp_host, smtp_port, timeout=5) as server:
                    if cfg.get("use_tls", True):
                        server.starttls()
                    if cfg.get("smtp_user") and cfg.get("smtp_password"):
                        server.login(cfg["smtp_user"], cfg["smtp_password"])
                    server.send_message(msg)

            await asyncio.to_thread(_send)
            return "DELIVERED", f"Email accepted by SMTP server {smtp_host}"
        except Exception as exc:
            return "FAILED", f"SMTP delivery failed: {exc}"

    if not item.endpoint_url:
        return "FAILED", f"Missing endpoint_url for {provider} integration"

    safe_url = validate_outbound_url(item.endpoint_url)
    if provider == "slack":
        body = {"text": f"*[InfraMind {severity}] {title}*\n{message}"}
    elif provider == "teams":
        body = {"title": f"[InfraMind {severity}] {title}", "text": message}
    elif provider == "telegram":
        chat_id = cfg.get("chat_id", "")
        body = {"chat_id": chat_id, "text": f"[InfraMind {severity}] {title}\n{message}"}
    else:
        body = {"source": "InfraMind by VMAKITEC", "severity": severity, "title": title, "message": message}

    last_err = ""
    for attempt in range(3):
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.post(safe_url, json=body)
                if 200 <= resp.status_code < 300:
                    return "DELIVERED", f"Provider returned HTTP {resp.status_code}"
                last_err = f"HTTP {resp.status_code}: {resp.text[:160]}"
        except Exception as exc:
            last_err = str(exc)
        if attempt < 2:
            await asyncio.sleep(0.3 * (2 ** attempt))

    return "FAILED", f"Delivery failed after 3 attempts: {last_err}"


def _serialize_integration(item: NotificationIntegration) -> Dict[str, Any]:
    data = item.to_dict()
    data["endpoint_configured"] = bool(data.pop("endpoint_url", None))
    return data


@router.get("", response_model=List[Dict[str, Any]])
async def list_integrations(
    ctx: Optional[Dict[str, Any]] = Depends(get_optional_auth_context),
    db: AsyncSession = Depends(get_db),
) -> List[Dict[str, Any]]:
    stmt = select(NotificationIntegration).order_by(desc(NotificationIntegration.created_at))
    if ctx:
        stmt = stmt.where(NotificationIntegration.organization_id == ctx["org_id"])
    else:
        stmt = stmt.where(NotificationIntegration.organization_id.is_(None))
    rows = (await db.execute(stmt)).scalars().all()
    return [_serialize_integration(r) for r in rows]


@router.post("", response_model=Dict[str, Any], status_code=status.HTTP_201_CREATED)
async def create_integration(
    payload: IntegrationCreatePayload,
    ctx: Optional[Dict[str, Any]] = Depends(get_optional_auth_context),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    if payload.endpoint_url:
        validate_outbound_url(payload.endpoint_url)
    cfg = redact_sensitive_data(payload.config or {})
    cfg["severity_filter"] = payload.severity_filter
    item = NotificationIntegration(
        organization_id=ctx["org_id"] if ctx else None,
        name=payload.name,
        provider=payload.provider.lower(),
        endpoint_url=payload.endpoint_url,
        config=cfg,
    )
    db.add(item)
    await db.flush()
    return _serialize_integration(item)


@router.post("/{integration_id}/test", response_model=Dict[str, Any])
async def test_integration_connection(
    integration_id: str,
    ctx: Optional[Dict[str, Any]] = Depends(get_optional_auth_context),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    item = (
        await db.execute(select(NotificationIntegration).where(NotificationIntegration.id == integration_id))
    ).scalar_one_or_none()
    if not item or (ctx and item.organization_id != ctx["org_id"]) or (not ctx and item.organization_id is not None):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Integration not found")

    now = datetime.now(timezone.utc)
    delivery_status, detail = await _deliver_to_provider(
        item,
        title="Connection Test",
        message="InfraMind by VMAKITEC notification channel verification.",
        severity="INFO",
    )

    item.last_test_status = delivery_status
    item.last_tested_at = now
    delivery = NotificationDelivery(
        integration_id=item.id,
        event_type="CONNECTION_TEST",
        status=delivery_status,
        status_detail=detail,
    )
    db.add(delivery)
    await db.flush()
    return {"integration_id": item.id, "status": delivery_status, "detail": detail, "tested_at": now.isoformat()}


@router.get("/deliveries", response_model=List[Dict[str, Any]])
async def list_deliveries(
    ctx: Optional[Dict[str, Any]] = Depends(get_optional_auth_context),
    db: AsyncSession = Depends(get_db),
) -> List[Dict[str, Any]]:
    if ctx:
        org_int_ids = list(
            (await db.execute(select(NotificationIntegration.id).where(NotificationIntegration.organization_id == ctx["org_id"]))).scalars().all()
        )
        if not org_int_ids:
            return []
        stmt = select(NotificationDelivery).where(NotificationDelivery.integration_id.in_(org_int_ids)).order_by(desc(NotificationDelivery.delivered_at)).limit(50)
    else:
        public_int_ids = list(
            (await db.execute(select(NotificationIntegration.id).where(NotificationIntegration.organization_id.is_(None)))).scalars().all()
        )
        if not public_int_ids:
            return []
        stmt = select(NotificationDelivery).where(NotificationDelivery.integration_id.in_(public_int_ids)).order_by(desc(NotificationDelivery.delivered_at)).limit(50)
    rows = (await db.execute(stmt)).scalars().all()
    return [r.to_dict() for r in rows]
