import asyncio
import os
import platform
import shutil
import subprocess
import time
from typing import Any, Dict, List
import httpx
from backend.app.core.config import settings
from backend.app.core.database import check_database_health
from backend.app.core.redis import redis_service
from backend.app.monitoring.host_collector import host_collector
from backend.app.monitoring.prometheus_client import prometheus_client


class InfrastructureDiscoveryService:
    """
    Automatic Infrastructure & Application Discovery.
    Discovers genuine host, container, GPU, database, cache, and HTTP targets.
    Explicitly marks unavailable probes rather than fabricating targets.
    """

    @staticmethod
    def discover_docker_containers() -> Dict[str, Any]:
        if not shutil.which("docker"):
            return {"available": False, "status": "UNAVAILABLE", "reason": "Docker CLI not installed", "containers": []}
        try:
            res = subprocess.run(
                ["docker", "ps", "--format", "{{.ID}}|{{.Names}}|{{.Image}}|{{.Status}}"],
                capture_output=True,
                text=True,
                timeout=3,
            )
            if res.returncode != 0:
                return {
                    "available": False,
                    "status": "UNAVAILABLE",
                    "reason": res.stderr.strip() or "Docker daemon unreachable",
                    "containers": [],
                }
            containers = []
            for line in res.stdout.strip().splitlines():
                parts = line.split("|", 3)
                if len(parts) == 4:
                    containers.append({
                        "id": parts[0],
                        "name": parts[1],
                        "image": parts[2],
                        "status": parts[3],
                        "data_source": "ACTUAL",
                    })
            return {"available": True, "status": "ACTIVE", "containers": containers}
        except Exception as exc:
            return {"available": False, "status": "UNAVAILABLE", "reason": str(exc), "containers": []}

    @staticmethod
    def discover_gpu_workloads() -> Dict[str, Any]:
        if not shutil.which("nvidia-smi"):
            return {"available": False, "status": "UNAVAILABLE", "reason": "No NVIDIA GPU / nvidia-smi detected", "gpus": []}
        try:
            res = subprocess.run(
                [
                    "nvidia-smi",
                    "--query-gpu=index,name,utilization.gpu,memory.used,memory.total,temperature.gpu",
                    "--format=csv,noheader,nounits",
                ],
                capture_output=True,
                text=True,
                timeout=3,
            )
            if res.returncode != 0:
                return {"available": False, "status": "UNAVAILABLE", "reason": res.stderr.strip(), "gpus": []}
            gpus = []
            for line in res.stdout.strip().splitlines():
                cols = [c.strip() for c in line.split(",")]
                if len(cols) >= 6:
                    gpus.append({
                        "index": int(cols[0]),
                        "name": cols[1],
                        "utilization_percent": float(cols[2]),
                        "memory_used_mb": float(cols[3]),
                        "memory_total_mb": float(cols[4]),
                        "temperature_c": float(cols[5]),
                        "data_source": "ACTUAL",
                    })
            return {"available": True, "status": "ACTIVE", "gpus": gpus}
        except Exception as exc:
            return {"available": False, "status": "UNAVAILABLE", "reason": str(exc), "gpus": []}

    @staticmethod
    def detect_kubernetes_environment() -> Dict[str, Any]:
        in_k8s = bool(os.getenv("KUBERNETES_SERVICE_HOST"))
        return {
            "available": in_k8s,
            "status": "ACTIVE" if in_k8s else "UNAVAILABLE",
            "cluster_host": os.getenv("KUBERNETES_SERVICE_HOST"),
            "namespace": os.getenv("POD_NAMESPACE"),
            "reason": None if in_k8s else "Not running inside a Kubernetes pod",
        }

    @staticmethod
    async def probe_http_endpoint(url: str) -> Dict[str, Any]:
        start = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(1.5, connect=0.8)) as client:
                resp = await client.get(url)
                latency_ms = round((time.perf_counter() - start) * 1000, 2)
                return {
                    "url": url,
                    "reachable": True,
                    "status_code": resp.status_code,
                    "latency_ms": latency_ms,
                    "data_source": "ACTUAL",
                }
        except Exception as exc:
            latency_ms = round((time.perf_counter() - start) * 1000, 2)
            return {
                "url": url,
                "reachable": False,
                "status_code": None,
                "latency_ms": latency_ms,
                "error": str(exc),
                "data_source": "ACTUAL",
            }

    @staticmethod
    async def get_full_discovery_inventory() -> Dict[str, Any]:
        host_meta = host_collector.get_host_metadata()
        (
            (db_ok, db_msg, db_lat),
            (redis_ok, redis_msg, redis_lat),
            (prom_ok, prom_msg, prom_lat),
            docker_info,
            gpu_info,
        ) = await asyncio.gather(
            check_database_health(),
            redis_service.check_health(),
            prometheus_client.check_health(),
            asyncio.to_thread(InfrastructureDiscoveryService.discover_docker_containers),
            asyncio.to_thread(InfrastructureDiscoveryService.discover_gpu_workloads),
        )
        k8s_info = InfrastructureDiscoveryService.detect_kubernetes_environment()

        return {
            "host": {
                **host_meta,
                "environment_type": "container" if os.path.exists("/.dockerenv") else "bare-metal/vm",
                "platform": platform.platform(),
                "data_source": "ACTUAL",
            },
            "databases_and_caches": [
                {
                    "name": "Primary Database",
                    "type": "postgresql" if "postgresql" in settings.DATABASE_URL else "sqlite",
                    "status": "HEALTHY" if db_ok else "UNHEALTHY",
                    "latency_ms": db_lat,
                    "details": db_msg,
                    "data_source": "ACTUAL",
                },
                {
                    "name": "Redis Broker",
                    "type": "redis",
                    "status": "HEALTHY" if redis_ok else "UNAVAILABLE",
                    "latency_ms": redis_lat,
                    "details": redis_msg,
                    "data_source": "ACTUAL",
                },
                {
                    "name": "Prometheus TSDB",
                    "type": "prometheus",
                    "status": "HEALTHY" if prom_ok else "UNAVAILABLE",
                    "latency_ms": prom_lat,
                    "details": prom_msg,
                    "data_source": "ACTUAL",
                },
            ],
            "docker": docker_info,
            "kubernetes": k8s_info,
            "gpu": gpu_info,
        }
