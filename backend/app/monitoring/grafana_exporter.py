"""Export only real InfraMind operator-process metrics to Grafana Cloud via OTLP HTTP.

Tenant telemetry, hostnames, addresses, logs and user identifiers are not sent.
"""
import asyncio
import time
from urllib.parse import urlsplit

import httpx
import psutil

from backend.app.core.config import settings
from backend.app.core.logging import logger


def enabled() -> bool:
    return bool(settings.GRAFANA_OTLP_URL and settings.GRAFANA_OTLP_USER and settings.GRAFANA_OTLP_TOKEN)


def metric_payload(process: psutil.Process) -> dict:
    timestamp = str(time.time_ns())
    values = {
        "inframind_operator_up": 1.0,
        "inframind_operator_process_rss_bytes": float(process.memory_info().rss),
        "inframind_operator_process_cpu_percent": float(process.cpu_percent(interval=None)),
        "inframind_operator_process_uptime_seconds": max(0.0, time.time() - process.create_time()),
    }
    return {"resourceMetrics": [{
        "resource": {"attributes": [{"key": "service.name", "value": {"stringValue": "inframind-operator"}}]},
        "scopeMetrics": [{"scope": {"name": "inframind.operator"}, "metrics": [
            {"name": name, "gauge": {"dataPoints": [{"timeUnixNano": timestamp, "asDouble": value}]}}
            for name, value in values.items()
        ]}],
    }]}


async def export_once(process: psutil.Process) -> None:
    endpoint = (settings.GRAFANA_OTLP_URL or "").rstrip("/")
    parsed = urlsplit(endpoint)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError("Grafana OTLP requires a clean HTTPS endpoint")
    if not endpoint.endswith("/v1/metrics"):
        endpoint += "/v1/metrics"
    payload = metric_payload(process)
    async with httpx.AsyncClient(timeout=8.0, auth=httpx.BasicAuth(settings.GRAFANA_OTLP_USER or "", settings.GRAFANA_OTLP_TOKEN or "")) as client:
        response = await client.post(endpoint, json=payload)
        response.raise_for_status()
        # HTTP 200 can still indicate partial rejection in OTLP.
        if response.content:
            data = response.json()
            rejected = data.get("partialSuccess", {}).get("rejectedDataPoints", 0)
            if int(rejected or 0) > 0:
                raise ValueError("Grafana rejected operator metric data points")


async def run() -> None:
    if not enabled():
        return
    process = psutil.Process()
    process.cpu_percent(interval=None)
    while True:
        try:
            await export_once(process)
            logger.info("Grafana Cloud accepted InfraMind operator metrics")
        except Exception as exc:
            # Avoid logging URLs, tokens, payloads or other credential details.
            logger.warning("Grafana operator export failed (%s)", type(exc).__name__)
        await asyncio.sleep(settings.GRAFANA_METRICS_INTERVAL_SECONDS)
