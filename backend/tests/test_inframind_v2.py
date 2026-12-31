from datetime import datetime, timedelta, timezone
import pytest
from httpx import ASGITransport, AsyncClient
from backend.app.main import app
from backend.app.services.forecast_service import ForecastingEngine


def test_predictive_minimum_data_and_backtesting():
    # Insufficient data guard
    short_disk = ForecastingEngine.estimate_disk_time_to_exhaustion([70.0, 71.0])
    assert short_disk["status"] == "INSUFFICIENT_DATA"
    assert short_disk["estimated_minutes_to_threshold"] is None

    # Growing disk time-to-exhaustion
    growing_disk = ForecastingEngine.estimate_disk_time_to_exhaustion([70.0, 72.0, 74.0, 76.0, 78.0, 80.0])
    assert growing_disk["status"] == "GROWING"
    assert growing_disk["estimated_minutes_to_threshold"] is not None
    assert growing_disk["estimated_minutes_to_threshold"] > 0

    # Memory growth
    mem = ForecastingEngine.detect_memory_growth([50.0, 52.0, 54.0, 56.0, 58.0])
    assert mem["status"] == "GROWING"

    # Walk-forward backtesting
    bt = ForecastingEngine.backtest_forecast([20.0, 21.0, 22.0, 23.0, 24.0, 25.0, 26.0, 27.0, 28.0])
    assert bt["status"] == "EVALUATED"
    assert bt["walk_forward_mae"] is not None


@pytest.mark.asyncio
async def test_disk_exhaustion_end_to_end_and_maintenance_suppression():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # 1. Register server for Disk Exhaustion Scenario
        reg = await client.post(
            "/api/servers",
            json={
                "hostname": "disk-test-node",
                "ip_address": "10.0.5.10",
                "os": "Linux Ubuntu 24.04",
                "environment": "production",
            },
        )
        assert reg.status_code == 201
        srv_id = reg.json()["id"]

        # 2. Stream growing disk utilization samples
        for disk_val in (76.0, 79.0, 82.0, 85.0, 88.0, 91.0):
            res = await client.post(
                "/api/agent/metrics",
                json={
                    "server_id": srv_id,
                    "agent_id": "disk-agent",
                    "timestamp": "2026-12-31T14:00:00Z",
                    "telemetry": {
                        "hostname": "disk-test-node",
                        "cpu": {"utilization_percent": 35.0},
                        "memory": {"utilization_percent": 50.0},
                        "disk": {"utilization_percent": disk_val},
                    },
                },
            )
            assert res.status_code == 200
        last_ingest = res.json()
        inc_id = last_ingest["incident_id"]
        assert inc_id is not None

        # 3. Predictive Risk Center reports GROWING disk time-to-exhaustion
        pred = await client.get(f"/api/intelligence/predictive?hostname={srv_id}")
        assert pred.status_code == 200
        assert pred.json()["disk_exhaustion"]["status"] == "GROWING"

        # 4. Orion investigation
        orion = await client.post("/api/orion/investigate", json={"query": "When could disk become full?"})
        assert orion.status_code == 200
        assert "disk_exhaustion_estimate" in orion.json()

        # 5. Recommendation ROTATE_LOGS_AND_CLEAN_TEMP -> Dry-Run -> Approve -> Resolve -> Postmortem
        recs = [r for r in (await client.get(f"/api/recommendations?server_id={srv_id}")).json() if r["action_type"] == "ROTATE_LOGS_AND_CLEAN_TEMP"]
        assert len(recs) >= 1
        rec_id = recs[0]["id"]
        dry = await client.post(f"/api/recommendations/{rec_id}/approve?dry_run=true")
        assert dry.json()["status"] == "DRY_RUN_PASSED"
        exe = await client.post(f"/api/recommendations/{rec_id}/approve?approver=lead-sre&dry_run=false")
        assert exe.json()["status"] == "VERIFIED"

        resolved = await client.post(f"/api/incidents/{inc_id}/resolve", json={"actor": "lead-sre"})
        assert resolved.json()["status"] == "RESOLVED"
        pm = await client.get(f"/api/incidents/{inc_id}/postmortem")
        assert pm.status_code == 200

        # 6. Maintenance window suppresses new incident creation
        now = datetime.now(timezone.utc)
        mw = await client.post(
            "/api/incidents/maintenance-windows",
            json={
                "name": "Disk Maintenance",
                "target_hostname": "disk-test-node",
                "starts_at": (now - timedelta(minutes=5)).isoformat(),
                "ends_at": (now + timedelta(minutes=30)).isoformat(),
            },
        )
        assert mw.status_code == 201
        suppressed = await client.post(
            "/api/agent/metrics",
            json={
                "server_id": srv_id,
                "agent_id": "disk-agent",
                "timestamp": now.isoformat(),
                "telemetry": {
                    "hostname": "disk-test-node",
                    "cpu": {"utilization_percent": 95.0},
                    "memory": {"utilization_percent": 95.0},
                    "disk": {"utilization_percent": 93.0},
                },
            },
        )
        assert suppressed.status_code == 200
        assert suppressed.json()["suppressed_by_maintenance"] is True
        assert suppressed.json()["incident_id"] is None


@pytest.mark.asyncio
async def test_isolated_demo_workspace_scenarios():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        res = await client.post("/api/demo/seed-scenarios")
        assert res.status_code == 200
        data = res.json()
        assert data["data_source"] == "SIMULATED_DEMO"
        assert len(data["scenarios"]) == 4
