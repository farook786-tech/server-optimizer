import time
from collections import deque
from datetime import datetime, timezone
from typing import Any, Deque, Dict, List
import numpy as np
from backend.app.core.database import engine
from backend.app.core.redis import redis_service
from backend.app.services.telemetry_buffer import telemetry_buffer


class SystemObservabilityService:
    """
    InfraMind Self-Observability Service.
    Monitors internal API latency, error counts, DB pool states, Redis availability,
    and telemetry ingestion throughput.
    """
    def __init__(self, max_history: int = 1000) -> None:
        self.request_latencies: Deque[float] = deque(maxlen=max_history)
        self.total_requests: int = 0
        self.total_errors: int = 0
        self.started_at: datetime = datetime.now(timezone.utc)

    def record_request(self, duration_ms: float, status_code: int) -> None:
        """Record an API request lifecycle measurement."""
        self.total_requests += 1
        self.request_latencies.append(duration_ms)
        if status_code >= 400:
            self.total_errors += 1

    def get_system_metrics(self) -> Dict[str, Any]:
        """
        Compute internal health & performance metrics.
        """
        latencies = list(self.request_latencies)
        if latencies:
            arr = np.array(latencies)
            p50 = float(np.percentile(arr, 50))
            p95 = float(np.percentile(arr, 95))
            p99 = float(np.percentile(arr, 99))
            avg = float(np.mean(arr))
        else:
            p50, p95, p99, avg = 0.0, 0.0, 0.0, 0.0

        error_rate = (self.total_errors / self.total_requests) if self.total_requests > 0 else 0.0
        uptime_seconds = (datetime.now(timezone.utc) - self.started_at).total_seconds()

        # Database pool metrics
        pool = engine.pool
        pool_status = {
            "driver": engine.name,
            "pool_size": pool.size() if hasattr(pool, "size") and callable(pool.size) else 1,
            "checked_in_connections": pool.checkedin() if hasattr(pool, "checkedin") and callable(pool.checkedin) else 0,
            "checked_out_connections": pool.checkedout() if hasattr(pool, "checkedout") and callable(pool.checkedout) else 0,
            "overflow": pool.overflow() if hasattr(pool, "overflow") and callable(pool.overflow) else 0,
        }

        return {
            "uptime_seconds": round(uptime_seconds, 1),
            "total_requests": self.total_requests,
            "total_errors": self.total_errors,
            "error_rate_percent": round(error_rate * 100, 2),
            "api_latency_ms": {
                "avg": round(avg, 2),
                "p50": round(p50, 2),
                "p95": round(p95, 2),
                "p99": round(p99, 2),
            },
            "database_pool": pool_status,
            "redis_connected": redis_service.is_connected,
            "telemetry_buffer": {
                "active_hosts": len(telemetry_buffer._buffers),
                "max_points_per_metric": telemetry_buffer.max_points,
            },
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }


observability_service = SystemObservabilityService()
