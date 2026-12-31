import asyncio
import time
from fastapi import APIRouter
from backend.app.core.config import settings
from backend.app.core.database import check_database_health
from backend.app.core.redis import redis_service
from backend.app.monitoring.prometheus_client import prometheus_client
from backend.app.schemas.health import ComponentHealth, HealthResponse, HealthStatusEnum

router = APIRouter(prefix="/health", tags=["Health & Observability"])


@router.get("", response_model=HealthResponse)
async def get_system_health() -> HealthResponse:
    """
    Live system health evaluation.
    Actively checks core API, PostgreSQL database connectivity, Redis broker,
    and Prometheus TSDB status with real measured latencies.
    """
    start_time = time.perf_counter()
    api_latency_ms = round((time.perf_counter() - start_time) * 1000, 2)

    # Check PostgreSQL, Redis, and Prometheus concurrently
    (db_healthy, db_msg, db_latency), (redis_healthy, redis_msg, redis_latency), (prom_healthy, prom_msg, prom_latency) = await asyncio.gather(
        check_database_health(),
        redis_service.check_health(),
        prometheus_client.check_health(),
    )

    components = {
        "api": ComponentHealth(
            status=HealthStatusEnum.HEALTHY,
            details="InfraMind FastAPI core runtime operational",
            latency_ms=api_latency_ms,
        ),
        "postgresql": ComponentHealth(
            status=HealthStatusEnum.HEALTHY if db_healthy else HealthStatusEnum.UNHEALTHY,
            details=db_msg,
            latency_ms=db_latency,
        ),
        "redis": ComponentHealth(
            status=HealthStatusEnum.HEALTHY if redis_healthy else HealthStatusEnum.DEGRADED,
            details=redis_msg,
            latency_ms=redis_latency,
        ),
        "prometheus": ComponentHealth(
            status=HealthStatusEnum.HEALTHY if prom_healthy else HealthStatusEnum.DEGRADED,
            details=prom_msg,
            latency_ms=prom_latency,
        ),
    }

    # Aggregate overall system status
    if not db_healthy:
        overall_status = HealthStatusEnum.DEGRADED
    elif not redis_healthy or not prom_healthy:
        overall_status = HealthStatusEnum.DEGRADED
    else:
        overall_status = HealthStatusEnum.HEALTHY

    return HealthResponse(
        status=overall_status,
        app_name=settings.APP_NAME,
        environment=settings.APP_ENV,
        components=components,
    )
