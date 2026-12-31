import pytest
from httpx import ASGITransport, AsyncClient
from backend.app.main import app


@pytest.mark.asyncio
async def test_multi_tenant_auth_rbac_and_isolation():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # 1. Register Org A (Owner)
        reg_a = await client.post(
            "/api/auth/register",
            json={
                "email": "owner-a@acme.io",
                "password": "StrongPassword!123",
                "full_name": "Alice Owner",
                "organization_name": "Acme Corp",
            },
        )
        assert reg_a.status_code == 201
        token_a = reg_a.json()["access_token"]
        headers_a = {"Authorization": f"Bearer {token_a}"}

        # 2. Invite a Viewer in Org A
        inv = await client.post(
            "/api/org/users",
            headers=headers_a,
            json={
                "email": "viewer-a@acme.io",
                "full_name": "Bob Viewer",
                "role": "viewer",
                "temporary_password": "ViewerPassword!123",
            },
        )
        assert inv.status_code == 201

        login_v = await client.post(
            "/api/auth/login",
            json={"email": "viewer-a@acme.io", "password": "ViewerPassword!123"},
        )
        assert login_v.status_code == 200
        headers_viewer = {"Authorization": f"Bearer {login_v.json()['access_token']}"}

        # Viewer must be blocked from creating API keys (403)
        denied = await client.post("/api/org/api-keys", headers=headers_viewer, json={"name": "unauthorized"})
        assert denied.status_code == 403

        # 3. Owner A creates and rotates an Agent API Key
        key_res = await client.post("/api/org/api-keys", headers=headers_a, json={"name": "prod-linux-01"})
        assert key_res.status_code == 201
        key_id = key_res.json()["id"]
        raw_key_1 = key_res.json()["raw_key"]

        # Valid agent ingestion using Org A's API key
        ingest_1 = await client.post(
            "/api/agent/metrics",
            headers={"X-Agent-Secret": raw_key_1},
            json={
                "server_id": "srv-acme-01",
                "agent_id": "agent-01",
                "timestamp": "2026-12-31T12:00:00Z",
                "telemetry": {"cpu": {"utilization_percent": 42.0}, "memory": {"utilization_percent": 55.0}, "disk": {"utilization_percent": 30.0}},
            },
        )
        assert ingest_1.status_code == 200
        assert ingest_1.json()["organization_id"] == reg_a.json()["organization"]["id"]

        # 4. Register Org B and verify tenant isolation (cannot rotate Org A's key)
        reg_b = await client.post(
            "/api/auth/register",
            json={
                "email": "owner-b@globex.io",
                "password": "StrongPassword!456",
                "full_name": "Eve Globex",
                "organization_name": "Globex Inc",
            },
        )
        assert reg_b.status_code == 201
        headers_b = {"Authorization": f"Bearer {reg_b.json()['access_token']}"}
        cross_tenant = await client.post(f"/api/org/api-keys/{key_id}/rotate", headers=headers_b)
        assert cross_tenant.status_code == 404

        # 5. Rotate key in Org A; old key must be rejected, new key accepted
        rot = await client.post(f"/api/org/api-keys/{key_id}/rotate", headers=headers_a)
        assert rot.status_code == 200
        raw_key_2 = rot.json()["raw_key"]

        rejected_old = await client.post(
            "/api/agent/heartbeat",
            headers={"X-Agent-Secret": raw_key_1},
            json={"server_id": "srv-acme-01", "agent_id": "agent-01"},
        )
        assert rejected_old.status_code == 401

        accepted_new = await client.post(
            "/api/agent/heartbeat",
            headers={"X-Agent-Secret": raw_key_2},
            json={"server_id": "srv-acme-01", "agent_id": "agent-01"},
        )
        assert accepted_new.status_code == 200


@pytest.mark.asyncio
async def test_observability_logs_traces_redaction_and_discovery():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        log_res = await client.post(
            "/api/observability/logs",
            json={
                "service_name": "checkout-api",
                "hostname": "node-1",
                "level": "ERROR",
                "message": "DB connection timeout",
                "trace_id": "trace-xyz-999",
                "attributes": {"db_password": "super-secret-value", "region": "us-east-1"},
            },
        )
        assert log_res.status_code == 201
        assert log_res.json()["attributes"]["db_password"] == "***REDACTED***"

        span_res = await client.post(
            "/api/observability/traces",
            json={
                "trace_id": "trace-xyz-999",
                "service_name": "checkout-api",
                "operation_name": "POST /pay",
                "duration_ms": 412.5,
                "status_code": "ERROR",
            },
        )
        assert span_res.status_code == 201

        corr = await client.get("/api/observability/correlate/trace-xyz-999")
        assert corr.status_code == 200
        assert len(corr.json()["logs"]) == 1
        assert len(corr.json()["spans"]) == 1

        disc = await client.get("/api/observability/discovery")
        assert disc.status_code == 200
        assert "host" in disc.json()

        targets = await client.get("/api/metrics/targets")
        assert targets.status_code == 200
        assert isinstance(targets.json(), list)


@pytest.mark.asyncio
async def test_orion_2_incidents_postmortem_business_impact_and_kill_switch():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # 1. Orion 2.0 contract
        orion_res = await client.post("/api/orion/investigate", json={"query": "Assess current host saturation"})
        assert orion_res.status_code == 200
        odata = orion_res.json()
        for field in (
            "observed_evidence",
            "affected_infrastructure",
            "possible_root_causes",
            "prediction_confidence",
            "supporting_metrics",
            "recommended_investigation_steps",
            "proposed_remediation",
            "known_uncertainties",
        ):
            assert field in odata

        # 2. Server + Incident deduplication, ack, resolve, postmortem, replay
        srv = await client.get("/api/servers/self")
        srv_id = srv.json()["id"]

        inc1 = await client.post(
            "/api/incidents",
            json={
                "server_id": srv_id,
                "title": "High CPU Saturation",
                "summary": "CPU > 92% for 5m",
                "severity": "P1_CRITICAL",
                "dedup_key": f"{srv_id}:cpu-high",
            },
        )
        assert inc1.status_code == 201
        assert inc1.json()["created"] is True
        inc_id = inc1.json()["incident"]["id"]

        inc2 = await client.post(
            "/api/incidents",
            json={
                "server_id": srv_id,
                "title": "High CPU Saturation",
                "summary": "CPU still > 92%",
                "severity": "P1_CRITICAL",
                "dedup_key": f"{srv_id}:cpu-high",
            },
        )
        assert inc2.status_code == 201
        assert inc2.json()["created"] is False
        assert inc2.json()["incident"]["id"] == inc_id

        ack = await client.post(f"/api/incidents/{inc_id}/acknowledge", json={"actor": "oncall-sre"})
        assert ack.status_code == 200
        assert ack.json()["status"] == "INVESTIGATING"

        res = await client.post(f"/api/incidents/{inc_id}/resolve", json={"actor": "oncall-sre", "resolution_note": "Scaled workers"})
        assert res.status_code == 200
        assert res.json()["status"] == "RESOLVED"

        pm = await client.get(f"/api/incidents/{inc_id}/postmortem")
        assert pm.status_code == 200
        assert pm.json()["timeline_event_count"] >= 3

        rep = await client.get(f"/api/incidents/{inc_id}/replay")
        assert rep.status_code == 200
        assert rep.json()["total_stages"] >= 3

        # 3. Business Impact
        bi = await client.get("/api/analytics/business-impact?window_days=30&hourly_cost_usd=2000")
        assert bi.status_code == 200
        assert "availability_percent" in bi.json()
        assert "estimated_business_impact_usd" in bi.json()

        # 4. Integrations test
        integ = await client.post("/api/integrations", json={"name": "SRE Slack", "provider": "slack", "endpoint_url": "https://hooks.slack.com/services/T00/B00/XXX"})
        assert integ.status_code == 201
        test_res = await client.post(f"/api/integrations/{integ.json()['id']}/test")
        assert test_res.status_code == 200
        assert test_res.json()["status"] == "FAILED"

        # 5. Kill switch blocks execution
        ks_on = await client.post("/api/recommendations/kill-switch", json={"enabled": True, "actor": "lead-sre"})
        assert ks_on.status_code == 200
        assert ks_on.json()["automation_kill_switch"] is True
        blocked = await client.post("/api/recommendations/any-id/approve?dry_run=false")
        assert blocked.status_code == 423
        await client.post("/api/recommendations/kill-switch", json={"enabled": False, "actor": "lead-sre"})
