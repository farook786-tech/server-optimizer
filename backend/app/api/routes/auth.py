from datetime import datetime, timedelta, timezone
import re
from typing import Any, Dict, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from backend.app.core.database import get_db
from backend.app.core.security import (
    create_access_token,
    hash_password,
    require_auth_context,
    verify_password,
)
from backend.app.models.audit import AuditLog
from backend.app.models.tenant import Organization, User, UserRole

router = APIRouter(prefix="/auth", tags=["Authentication & Workspaces"])


class RegisterPayload(BaseModel):
    email: str = Field(..., min_length=5, max_length=255)
    password: str = Field(..., min_length=8, max_length=128)
    full_name: str = Field(..., min_length=2, max_length=128)
    organization_name: str = Field(..., min_length=2, max_length=128)


class LoginPayload(BaseModel):
    email: str
    password: str


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return slug or "workspace"


@router.post("/register", response_model=Dict[str, Any], status_code=status.HTTP_201_CREATED)
async def register_user_and_org(
    payload: RegisterPayload,
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Register a new enterprise organization and its initial Owner user."""
    existing_user = (
        await db.execute(select(User).where(User.email == payload.email.lower()))
    ).scalar_one_or_none()
    if existing_user:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email is already registered")

    base_slug = _slugify(payload.organization_name)
    slug = base_slug
    suffix = 1
    while (await db.execute(select(Organization).where(Organization.slug == slug))).scalar_one_or_none():
        suffix += 1
        slug = f"{base_slug}-{suffix}"

    org = Organization(
        name=payload.organization_name,
        slug=slug,
        plan_tier="trial",
        subscription_status="trialing",
        trial_ends_at=datetime.now(timezone.utc) + timedelta(days=14),
        max_servers=5,
        data_retention_days=14,
        entitlements={"orion_ai": True, "digital_twin": True, "automation": False},
    )
    db.add(org)
    await db.flush()

    user = User(
        organization_id=org.id,
        email=payload.email.lower(),
        full_name=payload.full_name,
        password_hash=hash_password(payload.password),
        role=UserRole.OWNER.value,
        last_login_at=datetime.now(timezone.utc),
    )
    db.add(user)
    db.add(
        AuditLog(
            organization_id=org.id,
            actor=user.email,
            action="ORG_AND_OWNER_REGISTERED",
            resource_type="organization",
            resource_id=org.id,
            details={"organization": org.name, "slug": org.slug},
        )
    )
    await db.flush()

    token = create_access_token(
        subject=user.id,
        organization_id=org.id,
        role=user.role,
        email=user.email,
    )
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "role": user.role,
            "organization_id": org.id,
        },
        "organization": {
            "id": org.id,
            "name": org.name,
            "slug": org.slug,
            "plan_tier": org.plan_tier,
        },
    }


@router.post("/login", response_model=Dict[str, Any])
async def login(
    payload: LoginPayload,
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Authenticate user and issue a tenant-scoped JWT."""
    user = (
        await db.execute(select(User).where(User.email == payload.email.lower()))
    ).scalar_one_or_none()
    if not user or not user.is_active or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")

    user.last_login_at = datetime.now(timezone.utc)
    org = (
        await db.execute(select(Organization).where(Organization.id == user.organization_id))
    ).scalar_one_or_none()

    token = create_access_token(
        subject=user.id,
        organization_id=user.organization_id,
        role=user.role,
        email=user.email,
    )
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "role": user.role,
            "organization_id": user.organization_id,
        },
        "organization": {
            "id": org.id if org else user.organization_id,
            "name": org.name if org else "Workspace",
            "slug": org.slug if org else "workspace",
            "plan_tier": org.plan_tier if org else "enterprise",
        },
    }


@router.get("/me", response_model=Dict[str, Any])
async def get_current_user(
    ctx: Dict[str, Any] = Depends(require_auth_context),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Return current authenticated user and organization details."""
    user = (await db.execute(select(User).where(User.id == ctx["sub"]))).scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    org = (
        await db.execute(select(Organization).where(Organization.id == user.organization_id))
    ).scalar_one_or_none()
    return {
        "user": {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "role": user.role,
            "organization_id": user.organization_id,
        },
        "organization": {
            "id": org.id,
            "name": org.name,
            "slug": org.slug,
            "plan_tier": org.plan_tier,
            "hourly_downtime_cost_usd": org.hourly_downtime_cost_usd,
            "sla_target_percent": org.sla_target_percent,
            "automation_kill_switch": org.automation_kill_switch,
        }
        if org
        else None,
    }
