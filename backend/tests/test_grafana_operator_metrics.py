import json
from types import SimpleNamespace

import httpx
import pytest

from backend.app.core.config import settings
from backend.app.monitoring import grafana_exporter
from backend.app.monitoring.prometheus_client import PrometheusClient


class SampleProcess:
    def memory_info(self):
        return SimpleNamespace(rss=123456)

    def cpu_percent(self, interval=None):
        return 4.5

    def create_time(self):
        return 1.0


def test_operator_metrics_are_numeric_and_do_not_include_tenant_data():
    payload = grafana_exporter.metric_payload(SampleProcess())
    metrics = payload["resourceMetrics"][0]["scopeMetrics"][0]["metrics"]
    assert {m["name"] for m in metrics} == {
        "inframind_operator_up", "inframind_operator_process_rss_bytes",
        "inframind_operator_process_cpu_percent", "inframind_operator_process_uptime_seconds",
    }
    for metric in metrics:
        point = metric["gauge"]["dataPoints"][0]
        assert int(point["timeUnixNano"]) > 0
        assert isinstance(point["asDouble"], float)
        assert "attributes" not in point


@pytest.mark.asyncio
async def test_export_posts_authenticated_otlp_and_rejects_partial_failures(monkeypatch):
    monkeypatch.setattr(settings, "GRAFANA_OTLP_URL", "https://example.test/otlp")
    monkeypatch.setattr(settings, "GRAFANA_OTLP_USER", "test-instance")
    monkeypatch.setattr(settings, "GRAFANA_OTLP_TOKEN", "test-token")
    calls = []

    def handler(request):
        calls.append(request)
        assert request.url.path == "/otlp/v1/metrics"
        assert request.headers["authorization"].startswith("Basic ")
        assert json.loads(request.content)["resourceMetrics"]
        return httpx.Response(200, json={"partialSuccess": {"rejectedDataPoints": "1"}} if len(calls) > 1 else {})

    original = httpx.AsyncClient
    monkeypatch.setattr(grafana_exporter.httpx, "AsyncClient", lambda **kwargs: original(transport=httpx.MockTransport(handler), **kwargs))
    await grafana_exporter.export_once(SampleProcess())
    with pytest.raises(ValueError, match="rejected"):
        await grafana_exporter.export_once(SampleProcess())


@pytest.mark.asyncio
async def test_cloud_query_health_requires_recent_actual_metrics(monkeypatch):
    monkeypatch.setattr(settings, "PROMETHEUS_USER", "test-instance")
    monkeypatch.setattr(settings, "PROMETHEUS_TOKEN", "read-token")
    sample_age = [None]

    def handler(request):
        assert request.url.path == "/api/prom/api/v1/query"
        assert request.headers["authorization"].startswith("Basic ")
        assert "timestamp(inframind_operator_up)" in request.url.params["query"]
        results = [] if sample_age[0] is None else [{"value": [1, str(sample_age[0])]}]
        return httpx.Response(200, json={"status": "success", "data": {"result": results}})

    original = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: original(transport=httpx.MockTransport(handler), **kwargs))
    client = PrometheusClient("https://example.test/api/prom")
    assert not (await client.check_health())[0]
    sample_age[0] = 15
    assert (await client.check_health())[0]
    sample_age[0] = 100000
    assert not (await client.check_health())[0]
