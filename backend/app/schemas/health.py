from enum import Enum
from typing import Dict, Optional
from pydantic import BaseModel, Field
from datetime import datetime, timezone


class HealthStatusEnum(str, Enum):
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNHEALTHY = "unhealthy"
    NOT_CONFIGURED = "not_configured"


class ComponentHealth(BaseModel):
    status: HealthStatusEnum
    details: Optional[str] = None
    latency_ms: Optional[float] = None


class HealthResponse(BaseModel):
    status: HealthStatusEnum
    app_name: str = "InfraMind"
    environment: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    components: Dict[str, ComponentHealth]
