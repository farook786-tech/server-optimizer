from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from backend.app.core.database import get_db
from backend.app.core.security import (
    generate_api_key,
    hash_password,
    require_auth_context,
    require_roles,
)
from backend.app.models.audit import AuditLog
from backend.app.models.tenant import AgentApiKey, Organization, UsageMetric, User, UserRole

router = APIRouter(prefix="/org", tags=["Multi-Tenant Organization & RBAC"])


class OrgSettingsUpdate(BaseModel):
    name: Optional[str] = None
    hourly_downtime_cost_usd: Optional[float] = Field(None, ge=0.0)
    sla_target_percent: Optional[float] = Field(None, ge=90.0, le=100.0)
    max_servers: Optional[int] = Field(None, ge=1, le=100000)


class InviteUserPayload(BaseModel):
    email: str = Field(..., min_length=5, max_length=255)
    full_name: str = Field(..., min_length=2, max_length=128)
    role: UserRole = UserRole.SRE
    temporary_password: str = Field(..., min_length=8, max_length=128)


class ApiKeyCreatePayload(BaseModel):
    name: str = Field(..., min_length=2, max_length=128)


@router.get("/settings", response_model=Dict[str, Any])
async def get_org_settings(
    ctx: Dict[str, Any] = Depends(require_auth_context),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    org = (
        await db.execute(select(Organization).where(Organization.id == ctx["org_id"]))
    ).scalar_one_or_none()
    if not org:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found")
    return org.to_dict()


@router.patch("/settings", response_model=Dict[str, Any])
async def update_org_settings(
    payload: OrgSettingsUpdate,
    ctx: Dict[str, Any] = Depends(require_roles("owner", "admin")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    org = (
        await db.execute(select(Organization).where(Organization.id == ctx["org_id"]))
    ).scalar_one_or_none()
    if not org:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(org, k, v)
    db.add(
        AuditLog(
            organization_id=org.id,
            actor=ctx["email"],
            action="ORG_SETTINGS_UPDATED",
            resource_type="organization",
            resource_id=org.id,
            details=payload.model_dump(exclude_unset=True),
        )
    )
    await db.flush()
    await db.refresh(org)
    return org.to_dict()


@router.get("/users", response_model=List[Dict[str, Any]])
async def list_org_users(
    ctx: Dict[str, Any] = Depends(require_auth_context),
    db: AsyncSession = Depends(get_db),
) -> List[Dict[str, Any]]:
    users = (
        await db.execute(select(User).where(User.organization_id == ctx["org_id"]))
    ).scalars().all()
    return [
        {
            "id": u.id,
            "email": u.email,
            "full_name": u.full_name,
            "role": u.role,
            "is_active": u.is_active,
            "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None,
        }
        for u in users
    ]


@router.post("/users", response_model=Dict[str, Any], status_code=status.HTTP_201_CREATED)
async def invite_org_user(
    payload: InviteUserPayload,
    ctx: Dict[str, Any] = Depends(require_roles("owner", "admin")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    existing = (
        await db.execute(select(User).where(User.email == payload.email.lower()))
    ).scalar_one_or_none()
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="User email already exists")

    user = User(
        organization_id=ctx["org_id"],
        email=payload.email.lower(),
        full_name=payload.full_name,
        password_hash=hash_password(payload.temporary_password),
        role=payload.role.value,
    )
    db.add(user)
    db.add(
        AuditLog(
            organization_id=ctx["org_id"],
            actor=ctx["email"],
            action="USER_INVITED",
            resource_type="user",
            resource_id=user.id,
            details={"email": user.email, "role": user.role},
        )
    )
    await db.flush()
    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "role": user.role,
        "organization_id": user.organization_id,
    }


@router.get("/api-keys", response_model=List[Dict[str, Any]])
async def list_api_keys(
    ctx: Dict[str, Any] = Depends(require_auth_context),
    db: AsyncSession = Depends(get_db),
) -> List[Dict[str, Any]]:
    keys = (
        await db.execute(
            select(AgentApiKey)
            .where(AgentApiKey.organization_id == ctx["org_id"])
            .order_by(desc(AgentApiKey.created_at))
        )
    ).scalars().all()
    return [
        {
            "id": k.id,
            "name": k.name,
            "key_prefix": k.key_prefix,
            "is_active": k.is_active,
            "last_used_at": k.last_used_at.isoformat() if k.last_used_at else None,
            "revoked_at": k.revoked_at.isoformat() if k.revoked_at else None,
        }
        for k in keys
    ]


@router.post("/api-keys", response_model=Dict[str, Any], status_code=status.HTTP_201_CREATED)
async def create_api_key(
    payload: ApiKeyCreatePayload,
    ctx: Dict[str, Any] = Depends(require_roles("owner", "admin", "sre")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    raw_key, key_prefix, key_hash = generate_api_key()
    key = AgentApiKey(
        organization_id=ctx["org_id"],
        name=payload.name,
        key_prefix=key_prefix,
        key_hash=key_hash,
    )
    db.add(key)
    db.add(
        AuditLog(
            organization_id=ctx["org_id"],
            actor=ctx["email"],
            action="API_KEY_CREATED",
            resource_type="agent_api_key",
            resource_id=key.id,
            details={"name": key.name, "key_prefix": key_prefix},
        )
    )
    await db.flush()
    return {
        "id": key.id,
        "name": key.name,
        "key_prefix": key.key_prefix,
        "raw_key": raw_key,
        "notice": "Store this key securely; it will not be shown again.",
    }


@router.post("/api-keys/{key_id}/rotate", response_model=Dict[str, Any])
async def rotate_api_key(
    key_id: str,
    ctx: Dict[str, Any] = Depends(require_roles("owner", "admin", "sre")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    old_key = (
        await db.execute(
            select(AgentApiKey).where(
                AgentApiKey.id == key_id,
                AgentApiKey.organization_id == ctx["org_id"],
            )
        )
    ).scalar_one_or_none()
    if not old_key:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="API key not found")

    old_key.is_active = False
    old_key.revoked_at = datetime.now(timezone.utc)

    raw_key, key_prefix, key_hash = generate_api_key()
    new_key = AgentApiKey(
        organization_id=ctx["org_id"],
        name=f"{old_key.name} (Rotated)",
        key_prefix=key_prefix,
        key_hash=key_hash,
    )
    db.add(new_key)
    db.add(
        AuditLog(
            organization_id=ctx["org_id"],
            actor=ctx["email"],
            action="API_KEY_ROTATED",
            resource_type="agent_api_key",
            resource_id=new_key.id,
            details={"rotated_from": old_key.id, "new_prefix": key_prefix},
        )
    )
    await db.flush()
    return {
        "id": new_key.id,
        "name": new_key.name,
        "key_prefix": new_key.key_prefix,
        "raw_key": raw_key,
        "revoked_key_id": old_key.id,
    }


@router.delete("/api-keys/{key_id}", response_model=Dict[str, Any])
async def revoke_api_key(
    key_id: str,
    ctx: Dict[str, Any] = Depends(require_roles("owner", "admin", "sre")),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    key = (
        await db.execute(
            select(AgentApiKey).where(
                AgentApiKey.id == key_id,
                AgentApiKey.organization_id == ctx["org_id"],
            )
        )
    ).scalar_one_or_none()
    if not key:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="API key not found")
    key.is_active = False
    key.revoked_at = datetime.now(timezone.utc)
    db.add(
        AuditLog(
            organization_id=ctx["org_id"],
            actor=ctx["email"],
            action="API_KEY_REVOKED",
            resource_type="agent_api_key",
            resource_id=key.id,
            details={"key_prefix": key.key_prefix},
        )
    )
    await db.flush()
    return {"status": "REVOKED", "id": key.id}


@router.get("/usage", response_model=Dict[str, Any])
async def get_org_usage(
    ctx: Dict[str, Any] = Depends(require_auth_context),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    rows = (
        await db.execute(
            select(UsageMetric.metric_name, func.sum(UsageMetric.quantity))
            .where(UsageMetric.organization_id == ctx["org_id"])
            .group_by(UsageMetric.metric_name)
        )
    ).all()
    return {
        "organization_id": ctx["org_id"],
        "usage_totals": {name: float(total or 0.0) for name, total in rows},
    }


@router.get("/audit-logs", response_model=List[Dict[str, Any]])
async def list_org_audit_logs(
    ctx: Dict[str, Any] = Depends(require_auth_context),
    db: AsyncSession = Depends(get_db),
) -> List[Dict[str, Any]]:
    logs = (
        await db.execute(
            select(AuditLog)
            .where(AuditLog.organization_id == ctx["org_id"])
            .order_by(desc(AuditLog.created_at))
            .limit(100)
        )
    ).scalars().all()
    return [l.to_dict() for l in logs]
