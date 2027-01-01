import uuid
from types import SimpleNamespace

import httpx
import pytest
from sqlalchemy import select

from agents import inframind_agent
from backend.app.core.config import settings
from backend.app.core.database import get_db
from backend.app.main import app
from backend.app.models.tenant import User
from backend.app.services import support_notifications


async def register(client, name):
    email = f"{name}-{uuid.uuid4().hex[:8]}@example.test"
    result = await client.post("/api/auth/register", json={"email": email, "password": "OnlyTestPassword!123", "full_name": "Beta QA", "organization_name": name})
    assert result.status_code == 201
    return {"Authorization": f"Bearer {result.json()['access_token']}"}, email


@pytest.mark.asyncio
async def test_ticket_persistence_notification_and_admin_access(monkeypatch):
    monkeypatch.setattr(settings, "SUPPORT_SLACK_WEBHOOK_URL", "https://hooks.slack.com/services/test/path/token")
    calls = []
    original = httpx.AsyncClient

    def handler(request):
        calls.append(request)
        assert "private description" not in request.content.decode()
        assert "example.test" not in request.content.decode()
        return httpx.Response(200, text="ok") if len(calls) == 1 else httpx.Response(503)

    async with original(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        owner, email = await register(client, "support-owner")
        other, _ = await register(client, "support-other")
        monkeypatch.setattr(support_notifications.httpx, "AsyncClient", lambda **kw: original(transport=httpx.MockTransport(handler), **kw))
        body = {"subject": "Test case", "description": "private description", "priority": "HIGH"}
        assert (await client.post("/api/saas/support-tickets", json=body)).status_code == 401
        saved = await client.post("/api/saas/support-tickets", headers=owner, json=body)
        assert saved.status_code == 201 and saved.json()["notification_status"] == "DELIVERED"
        failed = await client.post("/api/saas/support-tickets", headers=owner, json=body)
        assert failed.status_code == 201 and failed.json()["notification_status"] == "FAILED"
        assert len((await client.get("/api/saas/support-tickets", headers=owner)).json()) == 2
        assert (await client.get("/api/saas/support-tickets", headers=other)).json() == []
        assert (await client.get("/api/saas/admin/support-tickets", headers=owner)).status_code == 403
        async for db in app.dependency_overrides[get_db]():
            user = (await db.execute(select(User).where(User.email == email))).scalar_one()
            user.is_super_admin = True
            await db.commit()
        assert len((await client.get("/api/saas/admin/support-tickets", headers=owner)).json()) == 2
        ticket_id = saved.json()["id"]
        result = await client.patch(f"/api/saas/admin/support-tickets/{ticket_id}", headers=owner, json={"status": "RESOLVED"})
        assert result.status_code == 200 and result.json()["status"] == "RESOLVED"
        assert (await client.patch(f"/api/saas/admin/support-tickets/{ticket_id}", headers=other, json={"status": "OPEN"})).status_code == 403


def test_network_rate_uses_elapsed_time_and_handles_reset(monkeypatch):
    monkeypatch.setattr(inframind_agent, "_previous_network_sample", None)
    assert inframind_agent.network_rates(SimpleNamespace(bytes_recv=100, bytes_sent=200), 10) == (0, 0)
    assert inframind_agent.network_rates(SimpleNamespace(bytes_recv=300, bytes_sent=500), 12) == (100, 150)
    assert inframind_agent.network_rates(SimpleNamespace(bytes_recv=1, bytes_sent=2), 13) == (0, 0)


@pytest.mark.asyncio
async def test_real_host_sample_ingestion_is_tenant_scoped(monkeypatch):
    monkeypatch.setattr(settings, "APP_ENV", "production")
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        owner, _ = await register(client, "host-qa")
        other, _ = await register(client, "host-other")
        empty = (await client.post("/api/orion/investigate", headers=owner, json={"query": "Check my servers"})).json()
        assert empty["grounding_status"] == "INSUFFICIENT_DATA"
        assert empty["supporting_metrics"] is None and empty["predictions"] == []
        predictive = (await client.get("/api/intelligence/predictive", headers=owner)).json()
        assert predictive["status"] == "NO_TELEMETRY" and predictive["cpu_forecast"] == {}
        assert (await client.post("/api/recommendations/qa/approve", headers=owner)).status_code == 403
        keys = await client.post("/api/org/api-keys", headers=owner, json={"name": "test-host"})
        agent = {"X-Agent-Secret": keys.json()["raw_key"]}
        sample = inframind_agent.collect_snapshot()
        # Actual sampled utilization, but no real hostname or IP is published.
        name = "local-real-host-qa"
        sample["hostname"] = name
        server = await client.post("/api/agent/register", headers=agent, json={"hostname": name, "ip_address": "192.0.2.30", "os": "QA host", "environment": "staging"})
        assert server.status_code == 200
        sid = server.json()["id"]
        pending = (await client.post("/api/orion/investigate", headers=owner, json={"query": "Check server", "server_id": sid})).json()
        assert pending["grounding_status"] == "INSUFFICIENT_DATA"
        assert (await client.post("/api/orion/investigate", headers=other, json={"query": "Check server", "server_id": sid})).status_code == 404
        assert (await client.get(f"/api/intelligence/predictive?hostname={sid}", headers=other)).status_code == 404
        hb = await client.post("/api/agent/heartbeat", headers=agent, json={"server_id": sid, "agent_id": "qa", "cpu_utilization": sample["cpu"]["utilization_percent"]})
        assert hb.json()["status"] == "ACK"
        result = await client.post("/api/agent/metrics", headers=agent, json={"server_id": sid, "agent_id": "qa", "timestamp": sample["timestamp"], "telemetry": sample})
        assert result.status_code == 200
        live = (await client.get("/api/metrics/live", headers=owner)).json()
        assert live["hostname"] == name
        assert live["cpu"]["utilization_percent"] == sample["cpu"]["utilization_percent"]
        analysis = (await client.post("/api/orion/investigate", headers=owner, json={"query": "Check this server", "server_id": sid})).json()
        assert analysis["target_host"] == name
        assert analysis["supporting_metrics"]["cpu_percent"] == sample["cpu"]["utilization_percent"]
        assert analysis["supporting_metrics"]["top_process"] is None
        assert analysis["predictions"] == []
        assert (await client.get("/api/metrics/live", headers=other)).json()["status"] == "NO_TELEMETRY"
