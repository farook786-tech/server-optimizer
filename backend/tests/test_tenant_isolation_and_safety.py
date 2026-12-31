from pathlib import Path
import pytest
from httpx import ASGITransport, AsyncClient
from backend.app.main import app
from backend.app.services.recommendation_service import SafeRemediationExecutor


def test_safe_remediation_blocks_traversal_and_non_log_files():
    # Reject directory outside allowlisted logs/
    blocked = SafeRemediationExecutor.plan_log_cleanup(target_dir=Path("backend/app").resolve())
    assert blocked["allowed"] is False
    assert blocked["files"] == []

    # Allowlogs dir and return manifest without deleting anything
    allowed = SafeRemediationExecutor.plan_log_cleanup(min_age_seconds=0)
    assert allowed["allowed"] is True
    for f in allowed["files"]:
        assert f["path"].endswith((".log", ".tmp"))


@pytest.mark.asyncio
async def test_two_org_strict_tenant_isolation_end_to_end():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # Register Org A & Org B
        reg_a = await client.post(
            "/api/auth/register",
            json={"email": "a@org-a.io", "password": "Password!123", "full_name": "Org A", "organization_name": "Org Alpha"},
        )
        reg_b = await client.post(
            "/api/auth/register",
            json={"email": "b@org-b.io", "password": "Password!456", "full_name": "Org B", "organization_name": "Org Beta"},
        )
        assert reg_a.status_code == 201 and reg_b.status_code == 201
        hdr_a = {"Authorization": f"Bearer {reg_a.json()['access_token']}"}
        hdr_b = {"Authorization": f"Bearer {reg_b.json()['access_token']}"}

        # Org A registers a server & creates an incident + high-disk recommendation
        srv_a = await client.post(
            "/api/servers",
            headers=hdr_a,
            json={"hostname": "alpha-node-01", "ip_address": "10.10.1.10", "os": "Linux 24.04", "environment": "production"},
        )
        assert srv_a.status_code == 201
        srv_a_id = srv_a.json()["id"]

        key_a = (await client.post("/api/org/api-keys", headers=hdr_a, json={"name": "alpha-agent"})).json()["raw_key"]
        ingest_a = await client.post(
            "/api/agent/metrics",
            headers={"X-Agent-Secret": key_a},
            json={
                "server_id": srv_a_id,
                "agent_id": "alpha-agent",
                "timestamp": "2026-12-31T15:00:00Z",
                "telemetry": {"hostname": "alpha-node-01", "cpu": {"utilization_percent": 92.0}, "memory": {"utilization_percent": 70.0}, "disk": {"utilization_percent": 89.0}},
            },
        )
        assert ingest_a.status_code == 200
        inc_a_id = ingest_a.json()["incident_id"]
        assert inc_a_id is not None

        # Org A sees its server, incident, and recommendations
        assert len((await client.get("/api/servers", headers=hdr_a)).json()) == 1
        assert len((await client.get("/api/incidents", headers=hdr_a)).json()) == 1
        recs_a = (await client.get("/api/recommendations", headers=hdr_a)).json()
        assert len(recs_a) >= 1
        rec_a_id = recs_a[0]["id"]

        # Org B MUST see ZERO of Org A's servers, incidents, or recommendations
        assert (await client.get("/api/servers", headers=hdr_b)).json() == []
        assert (await client.get("/api/incidents", headers=hdr_b)).json() == []
        assert (await client.get("/api/recommendations", headers=hdr_b)).json() == []

        # Org B MUST get 404 when directly accessing or mutating Org A's resources
        assert (await client.get(f"/api/servers/{srv_a_id}", headers=hdr_b)).status_code == 404
        assert (await client.get(f"/api/incidents/{inc_a_id}", headers=hdr_b)).status_code == 404
        assert (await client.post(f"/api/incidents/{inc_a_id}/acknowledge", headers=hdr_b, json={"actor": "eve"})).status_code == 404
        assert (await client.post(f"/api/recommendations/{rec_a_id}/approve", headers=hdr_b)).status_code == 404


@pytest.mark.asyncio
async def test_integration_workspace_isolation_and_truthful_validation():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        async def register(label):
            response = await client.post("/api/auth/register", json={
                "email": f"{label}@integration.test", "password": "Password!123",
                "full_name": f"Owner {label}", "organization_name": f"Integration {label}",
            })
            assert response.status_code == 201
            return {"Authorization": f"Bearer {response.json()['access_token']}"}

        a, b = await register("alpha"), await register("beta")
        payload = {"name": "Private webhook", "provider": "webhook", "endpoint_url": "https://example.com/private-token"}
        created = await client.post("/api/integrations", headers=a, json=payload)
        assert created.status_code == 201
        integration = created.json()
        assert "endpoint_url" not in integration
        assert integration["endpoint_configured"] is True
        path = f"/api/integrations/{integration['id']}/test"
        assert (await client.get("/api/integrations", headers=b)).json() == []
        assert (await client.get("/api/integrations")).json() == []
        assert (await client.post(path, headers=b)).status_code == 404
        assert (await client.post(path)).status_code == 404
        validated = await client.post(path, headers=a)
        assert validated.status_code == 200
        assert validated.json()["status"] == "FAILED"
        assert len((await client.get("/api/integrations/deliveries", headers=a)).json()) == 1
        assert (await client.get("/api/integrations/deliveries", headers=b)).json() == []
        assert (await client.get("/api/integrations/deliveries")).json() == []
        invalid = await client.post("/api/integrations", headers=a, json={**payload, "endpoint_url": "file:///etc/passwd"})
        assert invalid.status_code == 400
