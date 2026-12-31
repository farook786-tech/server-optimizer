import pytest
from httpx import ASGITransport, AsyncClient
from backend.app.main import app
from backend.app.services.telemetry_buffer import telemetry_buffer
from backend.app.monitoring.host_collector import host_collector


@pytest.mark.asyncio
async def test_real_telemetry_collection_and_buffer():
    # 1. Collect live telemetry from actual OS
    live = host_collector.collect_live_telemetry(include_processes=True)
    assert "cpu" in live
    assert "memory" in live
    assert "disk" in live
    assert "network" in live
    assert "hostname" in live
    assert live["cpu"]["cores"] > 0
    assert live["memory"]["total_mb"] > 0

    # 2. Ingest into telemetry buffer
    telemetry_buffer.record_sample(live["hostname"], live)
    history = telemetry_buffer.get_metric_history(live["hostname"], "cpu_utilization")
    assert len(history) >= 1
    assert isinstance(history[-1], float)

    # 3. Verify freshness check
    is_stale, last_seen = telemetry_buffer.is_stale(live["hostname"], timeout_seconds=60)
    assert is_stale is False
    assert last_seen is not None


@pytest.mark.asyncio
async def test_intelligence_overview_with_real_buffer():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        res = await client.get("/api/intelligence/overview")
        assert res.status_code == 200
        data = res.json()
        assert data["telemetry_freshness"]["status"] == "LIVE_STREAMING"
        assert "baseline" in data
        assert "anomaly" in data
        assert "forecast" in data
        assert "risk_assessment" in data
        assert "recent_time_series" in data
        assert data["risk_assessment"]["risk_score"] >= 0


@pytest.mark.asyncio
async def test_metrics_live_and_raw_prometheus():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # Test Live
        live_res = await client.get("/api/metrics/live")
        assert live_res.status_code == 200
        assert "cpu" in live_res.json()

        # Test Raw Prometheus exposition
        raw_res = await client.get("/api/metrics/raw")
        assert raw_res.status_code == 200
        assert "text/plain" in raw_res.headers.get("content-type", "")
        raw_text = raw_res.text
        assert "node_cpu_utilization_percent" in raw_text
        assert "node_memory_utilization_percent" in raw_text


@pytest.mark.asyncio
async def test_realtime_stream_payload_and_process_filtering():
    live = host_collector.collect_live_telemetry(include_processes=True)
    for proc in live.get("top_processes", []):
        assert proc["pid"] != 0
        assert proc["name"].lower() != "system idle process"

    telemetry_buffer.record_sample(live["hostname"], live)
    payload = telemetry_buffer._build_stream_payload(live)
    assert "intelligence" in payload
    assert payload["intelligence"] is not None
    assert "risk_assessment" in payload["intelligence"]
    assert "recent_time_series" in payload["intelligence"]


@pytest.mark.asyncio
async def test_recommendation_deduplication():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        res1 = await client.get("/api/recommendations")
        assert res1.status_code == 200
        count1 = len(res1.json())

        res2 = await client.get("/api/recommendations")
        assert res2.status_code == 200
        count2 = len(res2.json())
        assert count2 == count1
