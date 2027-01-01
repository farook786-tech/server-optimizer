from typing import Any, Dict, List, Optional, Set
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from backend.app.models.digital_twin import DependencyEdgeType, NodeType, TopologyEdge, TopologyNode
from backend.app.models.server import Server


class DigitalTwinService:
    """
    Digital Twin & Infrastructure Knowledge Graph Engine.
    Maintains graph topology, dependency relationships, and calculates failure blast radius.
    """
    @staticmethod
    async def initialize_default_topology(db: AsyncSession, host_server: Server) -> None:
        """
        Seed standard production topology graph anchored to the monitored server node.
        Topology:
          Web Ingress (LB) -> Core API Service (hosts on Server) -> Redis Cache & PostgreSQL DB
        """
        stmt = select(TopologyNode)
        existing = await db.execute(stmt)
        if existing.scalars().first():
            return  # Already seeded

        # Create Nodes
        lb_node = TopologyNode(name="Load Balancer / Ingress", node_type=NodeType.LOAD_BALANCER.value, health_score=100.0)
        api_node = TopologyNode(name="InfraMind Core API", node_type=NodeType.SERVICE.value, server_id=host_server.id, health_score=100.0)
        db_node = TopologyNode(name="Primary PostgreSQL DB", node_type=NodeType.DATABASE.value, health_score=100.0)
        cache_node = TopologyNode(name="Redis Event Cache", node_type=NodeType.QUEUE.value, health_score=100.0)
        host_node = TopologyNode(name=f"Host Node: {host_server.hostname}", node_type=NodeType.SERVER.value, server_id=host_server.id, health_score=100.0)

        db.add_all([lb_node, api_node, db_node, cache_node, host_node])
        await db.flush()

        # Create Edges
        edges = [
            TopologyEdge(source_node_id=lb_node.id, target_node_id=api_node.id, relationship_type=DependencyEdgeType.CALLS.value, is_critical_path=True),
            TopologyEdge(source_node_id=api_node.id, target_node_id=db_node.id, relationship_type=DependencyEdgeType.CONNECTS_TO.value, is_critical_path=True),
            TopologyEdge(source_node_id=api_node.id, target_node_id=cache_node.id, relationship_type=DependencyEdgeType.CONNECTS_TO.value, is_critical_path=False),
            TopologyEdge(source_node_id=host_node.id, target_node_id=api_node.id, relationship_type=DependencyEdgeType.HOSTS.value, is_critical_path=True),
        ]
        db.add_all(edges)
        await db.flush()

    @staticmethod
    async def get_topology_graph(
        db: AsyncSession,
        allowed_server_ids: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """Fetch nodes and edges, optionally scoped to allowed_server_ids for tenant isolation."""
        nodes_stmt = select(TopologyNode)
        if allowed_server_ids is not None:
            if not allowed_server_ids:
                return {"nodes": [], "edges": []}
            nodes_stmt = nodes_stmt.where(TopologyNode.server_id.in_(allowed_server_ids))
        edges_stmt = select(TopologyEdge)

        nodes_res = await db.execute(nodes_stmt)
        edges_res = await db.execute(edges_stmt)

        nodes = [
            {
                "id": n.id,
                "name": n.name,
                "type": n.node_type,
                "status": n.status,
                "health_score": n.health_score,
                "server_id": n.server_id,
            }
            for n in nodes_res.scalars().all()
        ]
        node_ids = {n["id"] for n in nodes}
        edges = [
            {
                "id": e.id,
                "source": e.source_node_id,
                "target": e.target_node_id,
                "relationship": e.relationship_type,
                "is_critical": e.is_critical_path,
            }
            for e in edges_res.scalars().all()
            if allowed_server_ids is None or (e.source_node_id in node_ids and e.target_node_id in node_ids)
        ]
        return {"nodes": nodes, "edges": edges}

    @staticmethod
    async def calculate_blast_radius(db: AsyncSession, root_node_id: str, allowed_server_ids: Optional[List[str]] = None) -> Dict[str, Any]:
        """
        Calculate failure blast radius by traversing downstream dependency edges from a failing node.
        """
        graph = await DigitalTwinService.get_topology_graph(db, allowed_server_ids=allowed_server_ids)
        nodes_by_id = {n["id"]: n for n in graph["nodes"]}
        
        if root_node_id not in nodes_by_id:
            return {"root_node": "Unknown", "affected_nodes": [], "blast_radius_score": 0.0}

        # Build adjacency graph
        adj: Dict[str, List[str]] = {}
        for edge in graph["edges"]:
            src, tgt = edge["source"], edge["target"]
            adj.setdefault(src, []).append(tgt)
            # Bidirectional impact for HOSTS or CALLS
            adj.setdefault(tgt, []).append(src)

        # BFS Traversal to collect affected components
        visited: Set[str] = set([root_node_id])
        queue = [root_node_id]
        affected_nodes = []

        while queue:
            curr = queue.pop(0)
            for neighbor in adj.get(curr, []):
                if neighbor not in visited:
                    visited.add(neighbor)
                    queue.append(neighbor)
                    if neighbor in nodes_by_id:
                        affected_nodes.append(nodes_by_id[neighbor])

        blast_score = round(min(len(affected_nodes) * 25.0, 100.0), 1)
        return {
            "root_node": nodes_by_id[root_node_id]["name"],
            "root_node_type": nodes_by_id[root_node_id]["type"],
            "total_impacted_components": len(affected_nodes),
            "blast_radius_score": blast_score,
            "impacted_entities": affected_nodes,
        }
