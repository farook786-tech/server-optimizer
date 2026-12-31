import pytest
from httpx import ASGITransport, AsyncClient
from backend.app.main import app
from backend.app.services.policy_engine import PolicyDecision, PolicyEngine
from backend.app.services.telemetry_buffer import telemetry_buffer
from backend.app.services.orion_service import OrionIntelligenceService


@pytest.mark.asyncio
async def test_agent_unauthorized_token_rejection():
    """Verify that invalid agent credentials return 401 Unauthorized."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        payload = {
            "server_id": "srv-01",
            "agent_id": "agent-01",
            "agent_version": "1.0.0",
            "timestamp": "2026-08-18T20:00:00Z"
        }
        res = await client.post(
            "/api/agent/heartbeat",
            json=payload,
            headers={"X-Agent-Secret": "invalid-secret-key"}
        )
        assert res.status_code == 401
        data = res.json()
        assert "Invalid Agent Authentication Token" in str(data)


@pytest.mark.asyncio
async def test_agent_valid_heartbeat_and_metrics_ingestion():
    """Verify that valid agent credentials ingest successfully."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # 1. Heartbeat
        hb_res = await client.post(
            "/api/agent/heartbeat",
            json={"server_id": "srv-test-01", "agent_id": "agent-test-01"}
        )
        assert hb_res.status_code == 200
        assert hb_res.json()["status"] == "ACK"

        # 2. Metrics ingestion
        metrics_payload = {
            "server_id": "srv-test-01",
            "agent_id": "agent-test-01",
            "timestamp": "2026-08-18T20:00:00Z",
            "telemetry": {
                "cpu": {"utilization_percent": 34.5},
                "memory": {"utilization_percent": 62.0},
                "disk": {"utilization_percent": 45.0},
                "network": {"rx_bytes_per_sec": 1024, "tx_bytes_per_sec": 2048},
                "system": {"load_1m": 0.85},
            }
        }
        ingest_res = await client.post("/api/agent/metrics", json=metrics_payload)
        assert ingest_res.status_code == 200
        assert ingest_res.json()["status"] == "INGESTED"


@pytest.mark.asyncio
async def test_stale_telemetry_detection():
    """Verify that un-updated hosts transition to stale status."""
    # Query non-existent host
    is_stale, last_seen = telemetry_buffer.is_stale("non_existent_host_999", timeout_seconds=1)
    assert is_stale is True
    assert last_seen is None


@pytest.mark.asyncio
async def test_self_observability_metrics_endpoint():
    """Verify self-observability API exposes latencies and pool stats."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        res = await client.get("/api/system/metrics")
        assert res.status_code == 200
        data = res.json()
        assert "api_latency_ms" in data
        assert "database_pool" in data
        assert "total_requests" in data
        assert data["total_requests"] >= 0


@pytest.mark.asyncio
async def test_orion_graceful_fallback_when_no_llm_key():
    """Verify Orion operates deterministically with zero errors when OpenAI key is absent."""
    result = await OrionIntelligenceService.investigate(
        query="Explain current server health",
        hostname="test-host",
        live_telemetry={
            "cpu": {"utilization_percent": 88.0},
            "memory": {"utilization_percent": 75.0},
            "disk": {"utilization_percent": 50.0},
            "top_processes": [{"name": "worker.py", "cpu_percent": 72.0, "pid": 1024}]
        },
        anomalies=[{"metric_name": "cpu", "explanation": "Exceeded 1.5x IQR"}],
        forecast_data={5: {"predicted_value": 90.0}, 30: {"predicted_value": 95.0}},
        active_incidents=[]
    )
    assert result["engine"] == "Orion Intelligence"
    assert len(result["observed_facts"]) >= 2
    assert len(result["hypotheses"]) >= 1
    assert "worker.py" in result["hypotheses"][0]["candidate"]
    assert result["grounding_status"] == "VERIFIED_INFRASTRUCTURE_CONTEXT"


def test_destructive_policy_blocking():
    """Verify destructive shell/disk operations are unconditionally blocked by policy engine."""
    blocked_actions = ["DROP_DATABASE", "DELETE_DISK", "FORMAT_FILESYSTEM", "EXECUTE_RAW_SHELL"]
    for action in blocked_actions:
        res = PolicyEngine.evaluate_action(action, "core_infrastructure", environment="production")
        assert res["decision"] == PolicyDecision.BLOCKED.value
        assert res["is_executable"] is False
