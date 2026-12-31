import time
from datetime import datetime, timezone
from typing import Any, Dict, Optional, Tuple
import httpx
from backend.app.core.config import settings
from backend.app.core.logging import logger


class PrometheusClient:
    """
    Async Prometheus TSDB HTTP API Client.
    Executes instant PromQL queries, range matrices, target health inspections,
    and metadata extractions.
    """
    def __init__(self, base_url: Optional[str] = None, timeout: float = 1.0) -> None:
        self.base_url = (base_url or settings.PROMETHEUS_URL).rstrip("/")
        self.timeout = timeout
        self._last_failed_ts: float = 0.0

    def _auth(self):
        if not settings.PROMETHEUS_USER and not settings.PROMETHEUS_TOKEN:
            return None
        if not (settings.PROMETHEUS_USER and settings.PROMETHEUS_TOKEN and self.base_url.startswith("https://")):
            raise ValueError("Prometheus credentials require a complete HTTPS configuration")
        return httpx.BasicAuth(settings.PROMETHEUS_USER, settings.PROMETHEUS_TOKEN)

    async def check_health(self) -> Tuple[bool, str, float]:
        """
        Check Prometheus server readiness via `/-/ready` endpoint.
        Returns: (is_healthy, message, latency_ms)
        """
        if self._last_failed_ts and (time.time() - self._last_failed_ts) < 15.0:
            return False, "Prometheus unreachable (cached cooldown)", 0.0
        start_time = time.perf_counter()
        try:
            auth = self._auth()
            async with httpx.AsyncClient(timeout=max(self.timeout, 5.0) if auth else self.timeout, auth=auth) as client:
                if auth:
                    response = await client.get(f"{self.base_url}/api/v1/query", params={"query": "time() - timestamp(inframind_operator_up)"})
                    latency_ms = round((time.perf_counter() - start_time) * 1000, 2)
                    if response.status_code != 200:
                        return False, f"Prometheus query returned status {response.status_code}", latency_ms
                    data = response.json()
                    if data.get("status") != "success":
                        return False, "Prometheus query unsuccessful", latency_ms
                    samples = data.get("data", {}).get("result", [])
                    max_age = max(180, settings.GRAFANA_METRICS_INTERVAL_SECONDS * 3)
                    if any(0 <= float(s["value"][1]) <= max_age for s in samples):
                        return True, "Grafana Cloud Prometheus: recent operator metrics verified", latency_ms
                    return False, "Prometheus reachable; waiting for recent operator metrics", latency_ms
                response = await client.get(f"{self.base_url}/-/ready")
                latency_ms = round((time.perf_counter() - start_time) * 1000, 2)
                if response.status_code == 200:
                    return True, "Prometheus TSDB ready", latency_ms
                return False, f"Prometheus returned status {response.status_code}", latency_ms
        except httpx.ConnectError:
            self._last_failed_ts = time.time()
            latency_ms = round((time.perf_counter() - start_time) * 1000, 2)
            return False, "Prometheus unreachable (Connection refused)", latency_ms
        except Exception as exc:
            self._last_failed_ts = time.time()
            latency_ms = round((time.perf_counter() - start_time) * 1000, 2)
            return False, f"Prometheus check failed: {type(exc).__name__}", latency_ms

    async def query(self, promql: str) -> Dict[str, Any]:
        """
        Execute instant PromQL query: GET /api/v1/query?query=...
        """
        async with httpx.AsyncClient(timeout=max(self.timeout, 5.0) if self._auth() else self.timeout, auth=self._auth()) as client:
            response = await client.get(
                f"{self.base_url}/api/v1/query",
                params={"query": promql}
            )
            response.raise_for_status()
            data = response.json()
            if data.get("status") != "success":
                raise ValueError(f"PromQL query failed: {data.get('error')}")
            return data.get("data", {})

    async def query_range(
        self,
        promql: str,
        start_time: datetime,
        end_time: datetime,
        step: str = "15s"
    ) -> Dict[str, Any]:
        """
        Execute range PromQL query: GET /api/v1/query_range?query=...&start=...&end=...&step=...
        """
        params = {
            "query": promql,
            "start": start_time.timestamp(),
            "end": end_time.timestamp(),
            "step": step
        }
        async with httpx.AsyncClient(timeout=max(self.timeout, 5.0) if self._auth() else self.timeout, auth=self._auth()) as client:
            response = await client.get(
                f"{self.base_url}/api/v1/query_range",
                params=params
            )
            response.raise_for_status()
            data = response.json()
            if data.get("status") != "success":
                raise ValueError(f"PromQL range query failed: {data.get('error')}")
            return data.get("data", {})

    async def get_targets(self) -> Dict[str, Any]:
        """
        Retrieve active scrape targets: GET /api/v1/targets
        """
        async with httpx.AsyncClient(timeout=self.timeout, auth=self._auth()) as client:
            response = await client.get(f"{self.base_url}/api/v1/targets")
            response.raise_for_status()
            return response.json().get("data", {})


# Global Prometheus client instance
prometheus_client = PrometheusClient()
