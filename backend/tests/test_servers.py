import pytest
from httpx import ASGITransport, AsyncClient
from backend.app.main import app


@pytest.mark.asyncio
async def test_server_registration_and_lifecycle():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # 1. Register a new server
        payload = {
            "hostname": "prod-edge-01.infra.internal",
            "ip_address": "10.0.1.45",
            "os": "Ubuntu 22.04 LTS",
            "environment": "production",
            "agent_version": "1.0.0",
            "cpu_cores": 8,
            "total_memory_mb": 16384,
            "total_disk_gb": 256,
            "tags": {"zone": "us-east-1a", "tier": "edge-proxy"}
        }
        res = await client.post("/api/servers", json=payload)
        assert res.status_code == 201
        server_data = res.json()
        assert server_data["hostname"] == "prod-edge-01.infra.internal"
        assert server_data["status"] == "PENDING"
        server_id = server_data["id"]

        # 2. Duplicate registration conflict
        dup_res = await client.post("/api/servers", json=payload)
        assert dup_res.status_code == 409

        # 3. Post Heartbeat (Healthy condition)
        hb_payload = {
            "cpu_utilization": 45.5,
            "memory_utilization": 52.0,
            "disk_utilization": 60.0,
            "agent_version": "1.0.0"
        }
        hb_res = await client.post(f"/api/servers/{server_id}/heartbeat", json=hb_payload)
        assert hb_res.status_code == 200
        assert hb_res.json()["status"] == "HEALTHY"

        # 4. Post Heartbeat (Degraded load condition)
        hb_high = {
            "cpu_utilization": 88.0,
            "memory_utilization": 60.0,
            "disk_utilization": 60.0,
        }
        hb_high_res = await client.post(f"/api/servers/{server_id}/heartbeat", json=hb_high)
        assert hb_high_res.status_code == 200
        assert hb_high_res.json()["status"] == "DEGRADED"

        # 5. List servers
        list_res = await client.get("/api/servers")
        assert list_res.status_code == 200
        assert any(s["id"] == server_id for s in list_res.json())


@pytest.mark.asyncio
async def test_get_self_host():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        res = await client.get("/api/servers/self")
        assert res.status_code == 200
        data = res.json()
        assert "hostname" in data
        assert data["status"] in ["HEALTHY", "DEGRADED", "CRITICAL", "PENDING"]
