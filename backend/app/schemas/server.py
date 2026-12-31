from datetime import datetime
from typing import Any, Dict, Optional
from pydantic import BaseModel, Field
from backend.app.models.server import ServerEnvironment, ServerStatus


class ServerBase(BaseModel):
    hostname: str = Field(..., min_length=1, max_length=255, description="Unique server hostname or FQDN")
    ip_address: str = Field(..., min_length=7, max_length=45, description="IPv4 or IPv6 address")
    os: str = Field(..., min_length=1, max_length=64, description="Operating system identifier")
    environment: ServerEnvironment = Field(default=ServerEnvironment.DEVELOPMENT, description="Deployment environment")
    agent_version: str = Field(default="1.0.0", description="Installed InfraMind agent version")
    tags: Optional[Dict[str, Any]] = Field(default_factory=dict, description="Custom metadata tags")


class ServerCreate(ServerBase):
    cpu_cores: Optional[int] = None
    total_memory_mb: Optional[int] = None
    total_disk_gb: Optional[int] = None


class ServerUpdate(BaseModel):
    ip_address: Optional[str] = None
    environment: Optional[ServerEnvironment] = None
    agent_version: Optional[str] = None
    tags: Optional[Dict[str, Any]] = None
    status: Optional[ServerStatus] = None


class ServerHeartbeat(BaseModel):
    cpu_utilization: Optional[float] = None
    memory_utilization: Optional[float] = None
    disk_utilization: Optional[float] = None
    agent_version: Optional[str] = None


class ServerResponse(ServerBase):
    id: str
    status: ServerStatus
    cpu_cores: Optional[int] = None
    total_memory_mb: Optional[int] = None
    total_disk_gb: Optional[int] = None
    last_heartbeat: Optional[datetime] = None
    health_reason: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
