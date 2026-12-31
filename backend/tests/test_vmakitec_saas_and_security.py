from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import threading
import pytest
from fastapi import HTTPException
from httpx import ASGITransport, AsyncClient
from backend.app.core.config import settings
from backend.app.core.security import validate_outbound_url
from backend.app.main import app


@pytest.mark.asyncio
async def test_real_webhook_delivery_and_failure_reporting():
    received = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            length = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(length).decode("utf-8"))
            received.append((self.path, body))
            if self.path == "/fail":
                self.send_response(500)
                self.end_headers()
                self.wfile.write(b"downstream error")
            else:
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"ok")

        def log_message(self, *args):
            return

    server = HTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ok_int = await client.post(
                "/api/integrations",
                json={"name": "Live Slack Test", "provider": "slack", "endpoint_url": f"http://127.0.0.1:{port}/ok"},
            )
            assert ok_int.status_code == 201
            ok_res = await client.post(f"/api/integrations/{ok_int.json()['id']}/test")
            assert ok_res.status_code == 200
            assert ok_res.json()["status"] == "DELIVERED"
            assert len(received) == 1

            fail_int = await client.post(
                "/api/integrations",
                json={"name": "Failing Webhook", "provider": "webhook", "endpoint_url": f"http://127.0.0.1:{port}/fail"},
            )
            fail_res = await client.post(f"/api/integrations/{fail_int.json()['id']}/test")
            assert fail_res.status_code == 200
            assert fail_res.json()["status"] == "FAILED"
    finally:
        server.shutdown()


def test_ssrf_blocks_private_targets_in_production(monkeypatch):
    monkeypatch.setattr(settings, "APP_ENV", "production")
    with pytest.raises(HTTPException) as exc:
        validate_outbound_url("http://169.254.169.254/latest/meta-data/")
    assert exc.value.status_code == 400
    with pytest.raises(HTTPException) as exc2:
        validate_outbound_url("http://127.0.0.1:8000/api/health")
    assert exc2.value.status_code == 400


@pytest.mark.asyncio
async def test_saas_billing_sandbox_support_super_admin_and_exports():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        reg = await client.post(
            "/api/auth/register",
            json={"email": "saas@vmakitec.io", "password": "Password!123", "full_name": "SaaS User", "organization_name": "VMAKITEC Pilot"},
        )
        assert reg.status_code == 201
        hdr = {"Authorization": f"Bearer {reg.json()['access_token']}"}

        # Non-super-admin blocked from /api/saas/admin/overview
        admin_denied = await client.get("/api/saas/admin/overview", headers=hdr)
        assert admin_denied.status_code == 403

        # Sandbox checkout updates plan
        chk = await client.post("/api/saas/billing/checkout-sandbox", headers=hdr, json={"plan_tier": "pro", "gateway": "stripe_sandbox"})
        assert chk.status_code == 201
        assert chk.json()["mode"] == "SANDBOX_ONLY"
        assert chk.json()["organization"]["plan_tier"] == "pro"

        # Support ticket
        tkt = await client.post("/api/saas/support-tickets", headers=hdr, json={"subject": "Need help", "description": "Checking agent setup"})
        assert tkt.status_code == 201

        # CSV & PDF Export
        csv_res = await client.get("/api/saas/reports/export?format=csv", headers=hdr)
        assert csv_res.status_code == 200
        assert "text/csv" in csv_res.headers["content-type"]

        pdf_res = await client.get("/api/saas/reports/export?format=pdf", headers=hdr)
        assert pdf_res.status_code == 200
        assert pdf_res.content.startswith(b"%PDF-1.4")

        # Tenant-scoped Orion investigation does not leak host telemetry when org has 0 servers
        orion_res = await client.post("/api/orion/investigate", headers=hdr, json={"query": "Check my servers"})
        assert orion_res.status_code == 200
        assert orion_res.json()["target_host"] == "no-servers-enrolled"
