from enum import Enum
from typing import Optional
from sqlalchemy import Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from backend.app.models.base import Base


class NodeType(str, Enum):
    APPLICATION = "APPLICATION"
    SERVICE = "SERVICE"
    CONTAINER = "CONTAINER"
    SERVER = "SERVER"
    DATABASE = "DATABASE"
    QUEUE = "QUEUE"
    LOAD_BALANCER = "LOAD_BALANCER"
    NETWORK = "NETWORK"


class DependencyEdgeType(str, Enum):
    CALLS = "CALLS"
    HOSTS = "HOSTS"
    CONNECTS_TO = "CONNECTS_TO"
    DEPENDS_ON = "DEPENDS_ON"
    REPLICATES_TO = "REPLICATES_TO"


class TopologyNode(Base):
    """
    Digital Twin Node representation in the Infrastructure Knowledge Graph.
    """
    __tablename__ = "topology_nodes"

    name: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    node_type: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    server_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("servers.id", ondelete="SET NULL"), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="HEALTHY", nullable=False)
    health_score: Mapped[float] = mapped_column(Float, default=100.0, nullable=False)
    metadata_payload: Mapped[Optional[dict]] = mapped_column(JSON, default=dict, nullable=True)


class TopologyEdge(Base):
    """
    Directional Dependency Edge in the Infrastructure Knowledge Graph.
    source_node_id -> target_node_id (e.g. API -> Database)
    """
    __tablename__ = "topology_edges"

    source_node_id: Mapped[str] = mapped_column(String(36), ForeignKey("topology_nodes.id", ondelete="CASCADE"), index=True, nullable=False)
    target_node_id: Mapped[str] = mapped_column(String(36), ForeignKey("topology_nodes.id", ondelete="CASCADE"), index=True, nullable=False)
    relationship_type: Mapped[str] = mapped_column(String(32), default=DependencyEdgeType.DEPENDS_ON.value, nullable=False)
    is_critical_path: Mapped[bool] = mapped_column(default=True, nullable=False)
    latency_threshold_ms: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
