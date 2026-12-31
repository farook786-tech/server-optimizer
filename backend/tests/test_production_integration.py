import pytest
from httpx import ASGITransport, AsyncClient
from backend.app.main import app


@pytest.mark.asyncio
async def test_org_isolation_metrics_live_intelligence_and_digital_twin():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # Register Org A and Org B
        reg_a = await client.post(
            "/api/auth/register",
            json={"email": "iso-a@vmakitec.tech", "password": "Password!123", "full_name": "Iso A", "organization_name": "Iso Alpha"},
        )
        reg_b = await client.post(
            "/api/auth/register",
            json={"email": "iso-b@vmakitec.tech", "password": "Password!123", "full_name": "Iso B", "organization_name": "Iso Beta"},
        )
        hdr_a = {"Authorization": f"Bearer {reg_a.json()['access_token']}"}
        hdr_b = {"Authorization": f"Bearer {reg_b.json()['access_token']}"}

        # Org A registers a server and sends telemetry
        srv_a = await client.post(
            "/api/servers",
            headers=hdr_a,
            json={"hostname": "iso-alpha-01", "ip_address": "10.30.0.1", "os": "Linux", "environment": "production"},
        )
        assert srv_a.status_code == 201
        srv_a_id = srv_a.json()["id"]

        key_a = (await client.post("/api/org/api-keys", headers=hdr_a, json={"name": "iso-a-key"})).json()["raw_key"]
        await client.post(
            "/api/agent/metrics",
            headers={"X-Agent-Secret": key_a},
            json={
                "server_id": srv_a_id,
                "agent_id": "agent-iso-a",
                "timestamp": "2026-12-31T16:00:00Z",
                "telemetry": {"hostname": "iso-alpha-01", "cpu": {"utilization_percent": 41.0}, "memory": {"utilization_percent": 52.0}, "disk": {"utilization_percent": 33.0}},
            },
        )

        # Org A sees its own live telemetry & intelligence
        live_a = (await client.get("/api/metrics/live", headers=hdr_a)).json()
        assert live_a.get("hostname") == "iso-alpha-01"

        # Org B MUST NOT see Org A's live telemetry, intelligence, or topology
        live_b = (await client.get("/api/metrics/live", headers=hdr_b)).json()
        assert live_b.get("status") == "NO_TELEMETRY"
        assert live_b.get("hostname") is None

        intel_b = (await client.get("/api/intelligence/overview", headers=hdr_b)).json()
        assert intel_b["telemetry_freshness"]["status"] == "NO_TELEMETRY"
        assert intel_b["telemetry"] is None

        topo_b = (await client.get("/api/digital-twin/topology", headers=hdr_b)).json()
        assert topo_b["nodes"] == []
        assert topo_b["edges"] == []

        blast_b = await client.get("/api/digital-twin/blast-radius/non-existent-node", headers=hdr_b)
        assert blast_b.status_code == 404


@pytest.mark.asyncio
async def test_sse_stream_ticket_requires_auth():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        unauth = await client.post("/api/metrics/stream-ticket")
        assert unauth.status_code == 401


@pytest.mark.asyncio
async def test_production_agent_registration_and_cross_tenant_rejection(monkeypatch):
    from backend.app.core.config import settings
    monkeypatch.setattr(settings, "APP_ENV", "production")
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        keys = []
        for suffix in ("alpha", "beta"):
            reg = await client.post("/api/auth/register", json={"email": f"agent-reg-{suffix}@example.test", "password": "Password!123", "full_name": "Test Owner", "organization_name": f"Agent Registration {suffix}"})
            assert reg.status_code == 201
            key = await client.post("/api/org/api-keys", headers={"Authorization": f"Bearer {reg.json()['access_token']}"}, json={"name": "agent"})
            assert key.status_code in (200, 201)
            keys.append({"X-Agent-Secret": key.json()["raw_key"]})
        node = {"hostname": "hosted-agent-reg-test", "ip_address": "192.0.2.10", "os": "Linux", "environment": "production"}
        first = await client.post("/api/agent/register", headers=keys[0], json=node)
        assert first.status_code == 200
        server_id = first.json()["id"]
        repeat = await client.post("/api/agent/register", headers=keys[0], json=node)
        assert repeat.json()["id"] == server_id
        duplicate = await client.post("/api/agent/register", headers=keys[1], json=node)
        assert duplicate.status_code == 409
        telemetry = {"server_id": server_id, "agent_id": "agent-1", "timestamp": "2026-12-31T12:00:00Z", "telemetry": {"cpu": {"utilization_percent": 42}}}
        denied = await client.post("/api/agent/metrics", headers=keys[1], json=telemetry)
        assert denied.status_code == 404
        denied = await client.post("/api/agent/heartbeat", headers=keys[1], json={"server_id": server_id, "agent_id": "agent-1"})
        assert denied.status_code == 404
