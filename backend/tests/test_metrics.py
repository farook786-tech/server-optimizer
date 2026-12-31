import pytest
from httpx import ASGITransport, AsyncClient
from backend.app.main import app


@pytest.mark.asyncio
async def test_live_metrics_and_host_telemetry():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # 1. Test Live Telemetry endpoint
        res = await client.get("/api/metrics/live")
        assert res.status_code == 200
        data = res.json()
        assert "cpu" in data
        assert "memory" in data
        assert "disk" in data
        assert "network" in data
        assert "system" in data
        assert "top_processes" in data
        assert isinstance(data["cpu"]["utilization_percent"], (int, float))
        assert isinstance(data["memory"]["utilization_percent"], (int, float))

        # 2. Test Host Metadata endpoint
        host_res = await client.get("/api/metrics/host")
        assert host_res.status_code == 200
        host_data = host_res.json()
        assert "hostname" in host_data
        assert "os" in host_data
        assert "cpu_logical_cores" in host_data

        # 3. Test Raw Prometheus Exposition endpoint
        raw_res = await client.get("/api/metrics/raw")
        assert raw_res.status_code == 200
        assert "text/plain" in raw_res.headers["content-type"]
        assert "node_cpu_utilization_percent" in raw_res.text
        assert "node_memory_utilization_percent" in raw_res.text
