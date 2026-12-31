import pytest
from httpx import ASGITransport, AsyncClient
from backend.app.core.config import Settings, settings
from backend.app.main import app


def test_production_secret_validation_rejects_defaults():
    insecure = Settings(
        APP_ENV="production",
        SECRET_KEY="inframind-dev-secret-change-in-production",
        POSTGRES_PASSWORD="inframind_secure_password",
        DATABASE_URL="sqlite+aiosqlite:///./inframind.db",
    )
    with pytest.raises(ValueError) as exc:
        insecure.validate_production_secrets()
    msg = str(exc.value)
    assert "SECRET_KEY" in msg
    assert "POSTGRES_PASSWORD" in msg
    assert "SQLite" in msg


def test_production_secret_validation_accepts_strong_config():
    secure = Settings(
        APP_ENV="production",
        SECRET_KEY="x" * 48,
        POSTGRES_PASSWORD="Str0ng!RandomDbPassword99",
        DATABASE_URL="postgresql+asyncpg://inframind:Str0ng!RandomDbPassword99@postgres:5432/inframind_db",
    )
    secure.validate_production_secrets()


@pytest.mark.asyncio
async def test_free_trial_default_and_server_limit_enforcement():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        reg = await client.post(
            "/api/auth/register",
            json={
                "email": "trial@vmakitec.tech",
                "password": "Password!123",
                "full_name": "Trial Owner",
                "organization_name": "Trial Org",
            },
        )
        assert reg.status_code == 201
        hdr = {"Authorization": f"Bearer {reg.json()['access_token']}"}
        me = await client.get("/api/auth/me", headers=hdr)
        assert me.status_code == 200
        org = me.json()["organization"]
        assert org["plan_tier"] == "trial"
        assert org["max_servers"] == 5 if "max_servers" in org else True

        # Register up to 5 servers (allowed), 6th must return 403
        for i in range(5):
            r = await client.post(
                "/api/servers",
                headers=hdr,
                json={"hostname": f"trial-node-{i}", "ip_address": f"10.0.1.{i+1}", "os": "Linux", "environment": "production"},
            )
            assert r.status_code == 201
        sixth = await client.post(
            "/api/servers",
            headers=hdr,
            json={"hostname": "trial-node-overflow", "ip_address": "10.0.1.99", "os": "Linux", "environment": "production"},
        )
        assert sixth.status_code == 403
        assert "Server limit reached" in sixth.text


@pytest.mark.asyncio
async def test_production_mode_blocks_anonymous_and_sandbox_checkout(monkeypatch):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # Obtain token in dev mode first
        reg = await client.post(
            "/api/auth/register",
            json={"email": "prod@vmakitec.tech", "password": "Password!123", "full_name": "Prod User", "organization_name": "Prod Org"},
        )
        token = reg.json()["access_token"]
        hdr = {"Authorization": f"Bearer {token}"}

        # Issue short-lived SSE ticket while authenticated
        ticket_res = await client.post("/api/metrics/stream-ticket", headers=hdr)
        assert ticket_res.status_code == 200
        assert ticket_res.json()["expires_in_seconds"] == 60

        # Flip to production mode
        monkeypatch.setattr(settings, "APP_ENV", "production")

        # Anonymous access blocked across telemetry/topology/intelligence/system
        for ep in ("/api/metrics/live", "/api/metrics/stream", "/api/digital-twin/topology", "/api/intelligence/overview", "/api/system/metrics"):
            resp = await client.get(ep)
            assert resp.status_code == 401, f"{ep} returned {resp.status_code}"

        # Long-lived JWT in SSE query string rejected in production
        jwt_sse = await client.get(f"/api/metrics/stream?token={token}")
        assert jwt_sse.status_code == 401

        # Sandbox checkout forbidden in production
        sbx = await client.post("/api/saas/billing/checkout-sandbox", headers=hdr, json={"plan_tier": "enterprise", "gateway": "stripe_sandbox"})
        assert sbx.status_code == 403
